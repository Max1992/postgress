import os
import sys
import shutil
import subprocess
from urllib.parse import urlparse, unquote

if len(sys.argv) < 3:
    print("Usage: <postgresql://user:pass@host:port/dbname> <output_dir>")
    sys.exit(1)

url = urlparse(sys.argv[1])
out_dir = sys.argv[2]
host = url.hostname or "localhost"
port = str(url.port or 5432)
user = unquote(url.username or "postgres")
dbname = url.path.lstrip("/")

print(f"[1/3] Cleaning target directory: {out_dir}...", flush=True)
if os.path.exists(out_dir):
    for item in os.listdir(out_dir):
        item_path = os.path.join(out_dir, item)
        if os.path.isdir(item_path):
            shutil.rmtree(item_path)
        else:
            os.unlink(item_path)
else:
    os.makedirs(out_dir, exist_ok=True)

print(f"[2/3] Connecting to {host}:{port} (database: {dbname}) and extracting objects...", flush=True)

cmd = [
    "python3", "-u", "-W", "ignore", "/usr/local/bin/pg_extractor.py",
    "--host", host,
    "--port", port,
    "--username", user,
    "--dbname", dbname,
    "--basedir", out_dir,
    "--getall",
    "--debug"
]

full_env = os.environ.copy()
if url.password:
    full_env["PGPASSWORD"] = unquote(url.password)

subprocess.run(cmd, env=full_env, check=True)

file_count = sum(len(files) for _, _, files in os.walk(out_dir))
print(f"[3/3] Done! Total files extracted: {file_count}", flush=True)
