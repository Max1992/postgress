import os
import sys
import tempfile
import subprocess
from urllib.parse import urlparse, unquote

if len(sys.argv) < 3:
    print("Usage: restore_data.py <db_url> <tables_list_file> [data_dir=/out/data]")
    sys.exit(1)

url = urlparse(sys.argv[1])
list_file = sys.argv[2]
data_dir = sys.argv[3] if len(sys.argv) > 3 else "/out/data"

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

tables = []
with open(list_file, "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "." in line:
            schema, table = line.split(".", 1)
        else:
            schema, table = "public", line
        tables.append((schema.strip('"'), table.strip('"')))

# Проверяем наличие всех CSV-файлов до старта транзакции
for schema, table in tables:
    csv_path = os.path.join(data_dir, f"{schema}.{table}.csv")
    if not os.path.isfile(csv_path):
        print(f"Error: Data file not found: {csv_path}", file=sys.stderr)
        sys.exit(1)

print(f"[1/2] Restoring data for {len(tables)} tables into '{dbname}'...", flush=True)

with tempfile.NamedTemporaryFile("w", suffix=".sql", encoding="utf-8", delete=False) as tf:
    script_path = tf.name
    tf.write("SET session_replication_role = 'replica';\n\n")

    for schema, table in tables:
        csv_path = os.path.join(data_dir, f"{schema}.{table}.csv")
        tf.write(f"\\echo '  -> Loading {schema}.{table}...'\n")
        tf.write(f'TRUNCATE TABLE "{schema}"."{table}";\n')
        tf.write(f'\\copy "{schema}"."{table}" FROM \'{csv_path}\' WITH (FORMAT csv, HEADER true, ENCODING \'UTF8\')\n')

        # Актуализируем последовательности (SERIAL и IDENTITY) до max(id) без изменения самих данных
        tf.write(f"""
DO $$
DECLARE
    col_name text;
    seq_name text;
    max_val bigint;
BEGIN
    FOR col_name IN
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = '{schema}' AND table_name = '{table}'
    LOOP
        seq_name := pg_get_serial_sequence('"{schema}"."{table}"', col_name);
        IF seq_name IS NOT NULL THEN
            EXECUTE format('SELECT MAX(%I) FROM %I.%I', col_name, '{schema}', '{table}') INTO max_val;
            IF max_val IS NOT NULL THEN
                PERFORM setval(seq_name, max_val, true);
            ELSE
                PERFORM setval(seq_name, 1, false);
            END IF;
        END IF;
    END LOOP;
END $$;
\n""")

    tf.write("SET session_replication_role = 'origin';\n")

try:
    res = subprocess.run(
        ["psql", "-v", "ON_ERROR_STOP=1", "--single-transaction", "-h", host, "-p", port, "-U", user, "-d", dbname, "-f", script_path],
        env=full_env
    )
    if res.returncode != 0:
        sys.exit(res.returncode)
finally:
    if os.path.exists(script_path):
        os.remove(script_path)

print("[2/2] Data restore completed successfully!", flush=True)
