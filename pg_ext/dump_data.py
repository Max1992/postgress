import os
import sys
import subprocess
from urllib.parse import urlparse, unquote

if len(sys.argv) < 3:
    print("Usage: dump_data.py <db_url> <tables_list_file> [output_dir=/out/data]")
    sys.exit(1)

url = urlparse(sys.argv[1])
list_file = sys.argv[2]
out_dir = sys.argv[3] if len(sys.argv) > 3 else "/out/data"

if not os.path.isfile(list_file):
    print(f"Error: Tables list file not found: {list_file}", file=sys.stderr)
    sys.exit(1)

host = url.hostname or "localhost"
port = str(url.port or 5432)
user = unquote(url.username or "postgres")
dbname = url.path.lstrip("/")

full_env = os.environ.copy()
if url.password:
    full_env["PGPASSWORD"] = unquote(url.password)

os.makedirs(out_dir, exist_ok=True)

tables = []
with open(list_file, "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        tables.append(line)

print(f"[1/2] Dumping {len(tables)} tables from '{dbname}' to '{out_dir}'...", flush=True)

for idx, tbl in enumerate(tables, start=1):
    if "." in tbl:
        schema, table = tbl.split(".", 1)
    else:
        schema, table = "public", tbl

    schema = schema.strip('"')
    table = table.strip('"')
    csv_path = os.path.join(out_dir, f"{schema}.{table}.csv")

    copy_sql = f'\\copy "{schema}"."{table}" TO \'{csv_path}\' WITH (FORMAT csv, HEADER true, ENCODING \'UTF8\')'
    res = subprocess.run(
        ["psql", "-v", "ON_ERROR_STOP=1", "-h", host, "-p", port, "-U", user, "-d", dbname, "-c", copy_sql],
        env=full_env, capture_output=True, text=True
    )
    if res.returncode != 0:
        print(f"  [ERROR] {schema}.{table}:\n{res.stderr.strip()}", file=sys.stderr)
        sys.exit(1)

    # Считаем количество выгруженных строк (минус строка заголовка)
    with open(csv_path, "r", encoding="utf-8") as cf:
        row_count = max(0, sum(1 for _ in cf) - 1)

    print(f"  [{idx}/{len(tables)}] {schema}.{table} -> {row_count} rows", flush=True)

print("[2/2] Data dump completed successfully!", flush=True)
