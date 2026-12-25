import os
import re
import sys
import glob
import subprocess
from urllib.parse import urlparse, unquote

if len(sys.argv) < 3:
    print("Usage: restore.py <postgresql://user:pass@host:port/dbname> <source_dir>")
    sys.exit(1)

url = urlparse(sys.argv[1])
source_dir = sys.argv[2]
host = url.hostname or "localhost"
port = str(url.port or 5432)
user = unquote(url.username or "postgres")
dbname = url.path.lstrip("/")

full_env = os.environ.copy()
if url.password:
    full_env["PGPASSWORD"] = unquote(url.password)

def wrap_constraint_if_not_exists(match: re.Match) -> str:
    full_stmt = match.group(0).strip()
    table_ref = match.group(1).strip().replace("'", "''")
    clean_con_name = match.group(2).strip('"').replace("'", "''")
    return (
        f"DO $$ BEGIN\n"
        f"    IF NOT EXISTS (\n"
        f"        SELECT 1 FROM pg_constraint\n"
        f"        WHERE conname = '{clean_con_name}'\n"
        f"          AND conrelid = '{table_ref}'::regclass\n"
        f"    ) THEN\n"
        f"        {full_stmt}\n"
        f"    END IF;\n"
        f"END $$;"
    )

def wrap_identity_if_not_exists(match: re.Match) -> str:
    full_stmt = match.group(0).strip()
    table_ref = match.group(1).strip().replace("'", "''")
    clean_col_name = match.group(2).strip().strip('"').replace("'", "''")
    return (
        f"DO $$ BEGIN\n"
        f"    IF EXISTS (\n"
        f"        SELECT 1 FROM pg_attribute\n"
        f"        WHERE attrelid = '{table_ref}'::regclass AND attname = '{clean_col_name}' AND attidentity = ''\n"
        f"    ) THEN\n"
        f"        {full_stmt}\n"
        f"    END IF;\n"
        f"END $$;"
    )

def make_idempotent(sql_text: str) -> str:
    # Если это функция или процедура, меняем только заголовок и не трогаем тело
    if re.search(r'^CREATE\s+(?:FUNCTION|PROCEDURE)\b', sql_text, flags=re.MULTILINE):
        return re.sub(
            r'^CREATE\s+(FUNCTION|PROCEDURE)\b',
            r'CREATE OR REPLACE \1',
            sql_text,
            flags=re.MULTILINE
        )

    sql_text = re.sub(
        r'^CREATE\s+(VIEW|AGGREGATE|RULE|TRIGGER)\b',
        r'CREATE OR REPLACE \1',
        sql_text,
        flags=re.MULTILINE
    )
    sql_text = re.sub(
        r'^CREATE\s+((?:UNIQUE\s+)?INDEX|MATERIALIZED\s+VIEW|TABLE|SCHEMA|SEQUENCE|EXTENSION)\b',
        r'CREATE \1 IF NOT EXISTS',
        sql_text,
        flags=re.MULTILINE
    )
    sql_text = re.sub(
        r'^ALTER TABLE(?:\s+ONLY)?\s+(.+?)\s+ADD CONSTRAINT\s+("[^"]+"|\S+)[\s\S]*?;',
        wrap_constraint_if_not_exists,
        sql_text,
        flags=re.MULTILINE
    )
    sql_text = re.sub(
        r'^ALTER TABLE(?:\s+ONLY)?\s+(.+?)\s+ALTER COLUMN\s+("[^"]+"|\S+)\s+ADD GENERATED[\s\S]*?;',
        wrap_identity_if_not_exists,
        sql_text,
        flags=re.MULTILINE
    )
    return sql_text

# 1. Проверяем существование базы и создаём при необходимости
print(f"[1/3] Checking if database '{dbname}' exists on {host}:{port}...", flush=True)
check_cmd = [
    "psql", "-h", host, "-p", port, "-U", user, "-d", "postgres",
    "-tAc", f"SELECT 1 FROM pg_database WHERE datname = '{dbname}'"
]
res = subprocess.run(check_cmd, env=full_env, capture_output=True, text=True, check=True)

if res.stdout.strip() != "1":
    print(f"      Database '{dbname}' not found. Creating...", flush=True)
    create_cmd = [
        "psql", "-h", host, "-p", port, "-U", user, "-d", "postgres",
        "-c", f'CREATE DATABASE "{dbname}";'
    ]
    subprocess.run(create_cmd, env=full_env, check=True)
else:
    print(f"      Database '{dbname}' already exists.", flush=True)

# 2. Автопоиск корневой папки с объектами
base_dir = source_dir
subfolders = [f.path for f in os.scandir(source_dir) if f.is_dir()]
if len(subfolders) == 1 and not any(os.path.basename(p) in ["tables", "schemas", "functions", "views"] for p in subfolders):
    base_dir = subfolders[0]

print(f"[2/3] Restoring schema from '{base_dir}' to '{dbname}'...", flush=True)

stages = [
    ("BASE OBJECTS", ["roles", "schemas", "extensions", "types", "domains", "sequences"]),
    ("TABLES", ["tables", "sequence_owned_by", "foreign_tables"]),
    ("CODE & VIEWS", ["functions", "procedures", "aggregates", "operators", "views", "materialized_views", "matviews"]),
    ("INDEXES & PRIMARY KEYS", ["indexes", "constraints"]),
    ("FOREIGN KEYS & TRIGGERS", ["fk_constraints", "triggers", "rules", "policies", "privileges"])
]

applied_total = 0
errors_total = 0

for stage_name, folders in stages:
    pending = []
    for folder in folders:
        folder_path = os.path.join(base_dir, folder)
        if os.path.exists(folder_path):
            pending.extend(sorted(glob.glob(os.path.join(folder_path, "**", "*.sql"), recursive=True)))

    if not pending:
        continue

    print(f"\n=== {stage_name} ({len(pending)} files) ===", flush=True)
    pass_num = 1

    while pending:
        next_pending = []
        last_errors = {}

        if pass_num > 1:
            print(f"  -- Retry pass #{pass_num} ({len(pending)} remaining files) --", flush=True)

        for f in pending:
            rel_name = os.path.relpath(f, base_dir)
            with open(f, "r", encoding="utf-8", errors="ignore") as sql_file:
                prepared_sql = make_idempotent(sql_file.read())

            proc = subprocess.run(
                ["psql", "-q", "-v", "ON_ERROR_STOP=1", "-h", host, "-p", port, "-U", user, "-d", dbname],
                input=prepared_sql,
                env=full_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore"
            )
            if proc.returncode == 0:
                print(f"  [OK] {rel_name}", flush=True)
                applied_total += 1
            else:
                next_pending.append(f)
                last_errors[f] = proc.stderr.strip()

        if len(next_pending) == len(pending):
            for f in next_pending:
                rel_name = os.path.relpath(f, base_dir)
                print(f"  [ERROR] {rel_name}:\n{last_errors[f]}", flush=True)
                errors_total += 1
            break

        pending = next_pending
        pass_num += 1

print(f"\n[3/3] Restore completed! Applied: {applied_total}, Errors: {errors_total}", flush=True)
