import os
import re
import sys
import shutil
import tempfile
import subprocess
from urllib.parse import urlparse, unquote

if len(sys.argv) < 3:
    print("Usage: dump.py <postgresql://user:pass@host:port/dbname> <output_dir>")
    sys.exit(1)

url = urlparse(sys.argv[1])
out_dir = sys.argv[2]
host = url.hostname or "localhost"
port = str(url.port or 5432)
user = unquote(url.username or "postgres")
dbname = url.path.lstrip("/")

full_env = os.environ.copy()
if url.password:
    full_env["PGPASSWORD"] = unquote(url.password)

print(f"[1/4] Cleaning target directory: {out_dir}...", flush=True)
if os.path.exists(out_dir):
    for item in os.listdir(out_dir):
        item_path = os.path.join(out_dir, item)
        if os.path.isdir(item_path):
            shutil.rmtree(item_path)
        else:
            os.unlink(item_path)
else:
    os.makedirs(out_dir, exist_ok=True)

TYPE_FOLDER_MAP = {
    "SCHEMA": "schemas",
    "EXTENSION": "extensions",
    "TYPE": "types",
    "DOMAIN": "domains",
    "SEQUENCE": "sequences",
    "TABLE": "tables",
    "FOREIGN TABLE": "foreign_tables",
    "FUNCTION": "functions",
    "PROCEDURE": "procedures",
    "AGGREGATE": "aggregates",
    "OPERATOR": "operators",
    "VIEW": "views",
    "MATERIALIZED VIEW": "materialized_views",
    "INDEX": "indexes",
    "CONSTRAINT": "constraints",
    "FK CONSTRAINT": "constraints",
    "TRIGGER": "triggers",
    "RULE": "rules",
    "POLICY": "policies",
    "ACL": "privileges",
    "DEFAULT ACL": "privileges",
}

noise_prefixes = (
    "\\restrict ",
    "\\unrestrict ",
    "-- PostgreSQL database dump",
    "-- Dumped from database version",
    "-- Dumped by pg_dump version",
    "-- Started on ",
    "-- Completed on ",
    "-- Name: ",
    "-- TOC entry ",
    "SET statement_timeout =",
    "SET lock_timeout =",
    "SET idle_in_transaction_session_timeout =",
    "SET transaction_timeout =",
    "SET client_encoding =",
    "SET standard_conforming_strings =",
    "SELECT pg_catalog.set_config('search_path'",
    "SET check_function_bodies =",
    "SET xmloption =",
    "SET client_min_messages =",
    "SET row_security =",
    "SET default_tablespace =",
    "SET default_table_access_method ="
)

def wrap_constraint_if_not_exists(match: re.Match) -> str:
    full_stmt = match.group(0).strip()
    raw_con_name = match.group(1)
    clean_con_name = raw_con_name.strip('"').replace("'", "''")
    indented_stmt = "\n".join("        " + line for line in full_stmt.splitlines())
    return (
        f"DO $$ BEGIN\n"
        f"    IF NOT EXISTS (\n"
        f"        SELECT 1 FROM pg_constraint WHERE conname = '{clean_con_name}'\n"
        f"    ) THEN\n"
        f"{indented_stmt}\n"
        f"    END IF;\n"
        f"END $$;"
    )

def wrap_identity_if_not_exists(match: re.Match) -> str:
    full_stmt = match.group(0).strip()
    table_ref = match.group(1).strip().replace("'", "''")
    raw_col_name = match.group(2).strip()
    clean_col_name = raw_col_name.strip('"').replace("'", "''")
    indented_stmt = "\n".join("        " + line for line in full_stmt.splitlines())
    return (
        f"DO $$ BEGIN\n"
        f"    IF EXISTS (\n"
        f"        SELECT 1 FROM pg_attribute\n"
        f"        WHERE attrelid = '{table_ref}'::regclass\n"
        f"          AND attname = '{clean_col_name}'\n"
        f"          AND attidentity = ''\n"
        f"    ) THEN\n"
        f"{indented_stmt}\n"
        f"    END IF;\n"
        f"END $$;"
    )

def clean_sql(raw_sql: str) -> str:
    cleaned = []
    for line in raw_sql.splitlines(keepends=True):
        stripped = line.strip()
        if stripped == "--" or any(stripped.startswith(p) for p in noise_prefixes):
            continue
        cleaned.append(line)
    text = "".join(cleaned).strip()
    if not text:
        return ""

    text = re.sub(
        r'^CREATE\s+(FUNCTION|PROCEDURE|VIEW|AGGREGATE|RULE|TRIGGER)\b',
        r'CREATE OR REPLACE \1',
        text,
        flags=re.MULTILINE
    )
    text = re.sub(
        r'^CREATE\s+((?:UNIQUE\s+)?INDEX|MATERIALIZED\s+VIEW|TABLE|SCHEMA|SEQUENCE)\b',
        r'CREATE \1 IF NOT EXISTS',
        text,
        flags=re.MULTILINE
    )
    text = re.sub(
        r'^ALTER TABLE\b[\s\S]*?\bADD CONSTRAINT\s+("[^"]+"|\S+)[\s\S]*?;',
        wrap_constraint_if_not_exists,
        text,
        flags=re.MULTILINE
    )
    text = re.sub(
        r'^ALTER TABLE(?:\s+ONLY)?\s+(.+?)\s+ALTER COLUMN\s+("[^"]+"|\S+)\s+ADD GENERATED[\s\S]*?;',
        wrap_identity_if_not_exists,
        text,
        flags=re.MULTILINE
    )
    return text + "\n"

def sanitize_filename(name: str) -> str:
    name = re.sub(r'\(.*?\)', '', name).strip()
    return re.sub(r'[^a-zA-Z0-9_.-]', '_', name)

with tempfile.TemporaryDirectory() as tmpdir:
    dump_file = os.path.join(tmpdir, "schema.dump")

    print(f"[2/4] Downloading full schema in single request from {host}:{port} ({dbname})...", flush=True)
    subprocess.run([
        "pg_dump",
        "-h", host,
        "-p", port,
        "-U", user,
        "-d", dbname,
        "--schema-only",
        "--format=custom",
        "-f", dump_file
    ], env=full_env, check=True)

    toc_res = subprocess.run(["pg_restore", "-l", dump_file], capture_output=True, text=True, check=True)
    
    grouped_entries = {}
    toc_pattern = re.compile(
        r'^(\d+;\s+\d+\s+\d+)\s+'
        r'(MATERIALIZED VIEW|FOREIGN TABLE|DEFAULT ACL|FK CONSTRAINT|[A-Z]+)\s+'
        r'(\S+)\s+'
        r'(.+?)\s+'
        r'(\S+)$'
    )

    for line in toc_res.stdout.splitlines():
        if line.startswith(";") or not line.strip():
            continue
        m = toc_pattern.match(line.strip())
        if not m:
            continue
        toc_id, obj_type, schema, obj_name, owner = m.groups()
        obj_type = obj_type.strip()
        folder = TYPE_FOLDER_MAP.get(obj_type)
        if not folder:
            continue

        safe_name = sanitize_filename(obj_name)
        fname = f"{safe_name}.sql" if schema == "-" else f"{schema}.{safe_name}.sql"
        key = (folder, fname)
        grouped_entries.setdefault(key, []).append(line)

    print(f"[3/4] Extracting and cleaning {len(grouped_entries)} object files locally...", flush=True)

    file_count = 0
    for (folder, fname), entries in grouped_entries.items():
        list_file = os.path.join(tmpdir, "item.list")
        with open(list_file, "w", encoding="utf-8") as lf:
            lf.write("\n".join(entries) + "\n")

        res = subprocess.run(
            ["pg_restore", "-L", list_file, "-f", "-", dump_file],
            capture_output=True, text=True, encoding="utf-8", errors="ignore"
        )
        cleaned_sql = clean_sql(res.stdout)
        if not cleaned_sql:
            continue

        if folder == "sequences" and ("OWNED BY" in cleaned_sql or "ADD GENERATED" in cleaned_sql):
            seq_lines = []
            owned_lines = []
            # Разделяем по точке с запятой, учитывая возможные блоки DO $$ ... END $$;
            parts = re.split(r'(?<=END \$\$;)\s*|;\s*(?:\n|$)', cleaned_sql)
            for stmt in parts:
                s = stmt.strip()
                if not s:
                    continue
                if not s.endswith(";"):
                    s += ";"
                if "OWNED BY" in s or "ADD GENERATED" in s:
                    owned_lines.append(s + "\n")
                else:
                    seq_lines.append(s + "\n")

            if seq_lines:
                target_folder = os.path.join(out_dir, "sequences")
                os.makedirs(target_folder, exist_ok=True)
                with open(os.path.join(target_folder, fname), "w", encoding="utf-8") as out_f:
                    out_f.write("\n".join(seq_lines))
                file_count += 1

            if owned_lines:
                owned_folder = os.path.join(out_dir, "sequence_owned_by")
                os.makedirs(owned_folder, exist_ok=True)
                with open(os.path.join(owned_folder, fname), "w", encoding="utf-8") as out_f:
                    out_f.write("\n".join(owned_lines))
                file_count += 1
        else:
            target_folder = os.path.join(out_dir, folder)
            os.makedirs(target_folder, exist_ok=True)
            with open(os.path.join(target_folder, fname), "w", encoding="utf-8") as out_f:
                out_f.write(cleaned_sql)
            file_count += 1

print(f"[4/4] Done! Total SQL files extracted and cleaned: {file_count}", flush=True)
