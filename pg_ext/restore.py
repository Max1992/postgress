import os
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

order = [
    "roles", "schemas", "extensions", "types", "domains", "sequences",
    "tables", "sequence_owned_by", "foreign_tables", "functions", "procedures",
    "aggregates", "operators", "views", "materialized_views", "matviews",
    "indexes", "constraints", "triggers", "rules", "policies", "privileges"
]

applied_total = 0
errors_total = 0

for folder in order:
    folder_path = os.path.join(base_dir, folder)
    if not os.path.exists(folder_path):
        continue
    pending = sorted(glob.glob(os.path.join(folder_path, "**", "*.sql"), recursive=True))
    total_in_folder = len(pending)
    if total_in_folder == 0:
        continue

    print(f"\n=== {folder.upper()} ({total_in_folder} files) ===", flush=True)
    pass_num = 1

    while pending:
        next_pending = []
        last_errors = {}

        if pass_num > 1:
            print(f"  -- Retry pass #{pass_num} ({len(pending)} remaining files) --", flush=True)

        for idx, f in enumerate(pending, start=1):
            fname = os.path.basename(f)
            # Флаг ON_ERROR_STOP=1 гарантирует, что psql вернёт код ошибки != 0 при сбое SQL
            proc = subprocess.run(
                ["psql", "-q", "-v", "ON_ERROR_STOP=1", "-h", host, "-p", port, "-U", user, "-d", dbname, "-f", f],
                env=full_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore"
            )
            if proc.returncode == 0:
                print(f"  [OK] {fname}", flush=True)
                applied_total += 1
            else:
                next_pending.append(f)
                last_errors[f] = proc.stderr.strip()

        # Если за целый проход ни один файл не продвинулся — значит остались неразрешимые ошибки
        if len(next_pending) == len(pending):
            for f in next_pending:
                fname = os.path.basename(f)
                print(f"  [ERROR] {fname}:\n{last_errors[f]}", flush=True)
                errors_total += 1
            break

        pending = next_pending
        pass_num += 1

print(f"\n[3/3] Restore completed! Applied: {applied_total}, Errors: {errors_total}", flush=True)
