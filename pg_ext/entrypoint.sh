#!/bin/sh
set -e

case "$1" in
  dump)
    if [ "$#" -lt 2 ]; then
      echo "Usage: dump <db_url> [output_dir=/out]"
      exit 1
    fi
    exec python3 -u /usr/local/bin/dump.py "$2" "${3:-/out}"
    ;;
  restore)
    if [ "$#" -lt 2 ]; then
      echo "Usage: restore <db_url> [source_dir=/out]"
      exit 1
    fi
    exec python3 -u /usr/local/bin/restore.py "$2" "${3:-/out}"
    ;;
  diff)
    if [ "$#" -lt 3 ]; then
      echo "Usage: diff <target_db_url> <--from-folder|--from-db> [output_sql_file] [folder_path=/out]"
      exit 1
    fi
    TARGET_URL="$2"
    OUT_FILE=""
    FOLDER_PATH="/out"
    DIRECTION=""

    shift 2
    for arg in "$@"; do
      case "$arg" in
        --from-folder|--from-db) DIRECTION="$arg" ;;
        *.sql)                   OUT_FILE="$arg" ;;
        *)                       FOLDER_PATH="$arg" ;;
      esac
    done

    if [ -z "$DIRECTION" ]; then
      echo "Error: Direction flag is required! Specify either --from-folder (folder -> DB) or --from-db (DB -> folder)." >&2
      exit 1
    fi

    BASE_URL=$(echo "$TARGET_URL" | sed -E 's|^([^?]+)/[^/?]+(\?.*)?$|\1|')
    QUERY_PARAMS=$(echo "$TARGET_URL" | sed -nE 's|^[^?]+(\?.*)$|\1|p')

    STAGE_DB="_migra_stage_tmp"
    STAGE_URL="${BASE_URL}/${STAGE_DB}${QUERY_PARAMS}"
    DEV_URL="${BASE_URL}/postgres${QUERY_PARAMS}"

    echo "[1/3] Building temporary stage database from '$FOLDER_PATH'..." >&2
    PGOPTIONS="-c client_min_messages=warning" psql "$DEV_URL" -q -c "DROP DATABASE IF EXISTS \"$STAGE_DB\";"
    python3 -u /usr/local/bin/restore.py "${BASE_URL}/${STAGE_DB}" "$FOLDER_PATH" >&2

    cleanup() {
      echo "[3/3] Cleaning up temporary stage database..." >&2
      PGOPTIONS="-c client_min_messages=warning" psql "$DEV_URL" -q -c "DROP DATABASE IF EXISTS \"$STAGE_DB\";" >/dev/null 2>&1 || true
    }
    trap cleanup EXIT

    echo "[2/3] Comparing schemas via migra ($DIRECTION)..." >&2
    set +e
    if [ "$DIRECTION" = "--from-db" ]; then
      DIFF_SQL=$(migra --unsafe "$STAGE_URL" "$TARGET_URL")
    else
      DIFF_SQL=$(migra --unsafe "$TARGET_URL" "$STAGE_URL")
    fi
    MIGRA_EXIT=$?
    set -e

    if [ "$MIGRA_EXIT" -ne 0 ] && [ "$MIGRA_EXIT" -ne 2 ]; then
      echo "Error running migra (exit code $MIGRA_EXIT)" >&2
      exit "$MIGRA_EXIT"
    fi

    if [ -n "$OUT_FILE" ]; then
      printf "%s\n" "$DIFF_SQL" > "$OUT_FILE"
      echo "Migration script saved to: $OUT_FILE" >&2
    else
      printf "%s\n" "$DIFF_SQL"
    fi
    ;;
  dump-data)
    if [ "$#" -lt 3 ]; then
      echo "Usage: dump-data <db_url> <tables_list_file> [output_dir=/out/data]"
      exit 1
    fi
    exec python3 -u /usr/local/bin/dump_data.py "$2" "$3" "${4:-/out/data}"
    ;;
  restore-data)
    if [ "$#" -lt 3 ]; then
      echo "Usage: restore-data <db_url> <tables_list_file> [data_dir=/out/data]"
      exit 1
    fi
    exec python3 -u /usr/local/bin/restore_data.py "$2" "$3" "${4:-/out/data}"
    ;;
  update)
    if [ "$#" -lt 3 ]; then
      echo "Usage: update <target_db_url> <sql_file>"
      exit 1
    fi
    TARGET_URL="$2"
    SQL_FILE="$3"

    if [ ! -f "$SQL_FILE" ]; then
      echo "Error: Migration file not found: $SQL_FILE" >&2
      exit 1
    fi

    # Безопасно извлекаем хост, порт и имя базы (без пароля) для отображения в логе
    TARGET_INFO=$(python3 -c "
import sys
from urllib.parse import urlparse
u = urlparse(sys.argv[1])
host = u.hostname or 'localhost'
port = u.port or 5432
db = u.path.lstrip('/')
print(f'{host}:{port} -> database \"{db}\"')
" "$TARGET_URL")

    echo "=== Applying migration file: $SQL_FILE ==="
    echo "=== Target: $TARGET_INFO ==="
    psql "$TARGET_URL" \
      -v ON_ERROR_STOP=1 \
      -v ECHO=queries \
      --single-transaction \
      -f "$SQL_FILE"
    echo "=== Migration completed successfully! ==="
    ;;
  *)
    exec "$@"
    ;;
esac
