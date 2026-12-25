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
    if [ "$#" -lt 2 ]; then
      echo "Usage: diff <target_db_url> [output_sql_file] [folder_path=/out]"
      exit 1
    fi
    TARGET_URL="$2"
    OUT_FILE="$3"
    FOLDER_PATH="${4:-/out}"

    # Отделяем базовый URL (без имени БД и параметров) и сами параметры (?...)
    BASE_URL=$(echo "$TARGET_URL" | sed -E 's|^([^?]+)/[^/?]+(\?.*)?$|\1|')
    QUERY_PARAMS=$(echo "$TARGET_URL" | sed -nE 's|^[^?]+(\?.*)$|\1|p')

    STAGE_DB="_migra_stage_tmp"
    STAGE_URL="${BASE_URL}/${STAGE_DB}${QUERY_PARAMS}"
    DEV_URL="${BASE_URL}/postgres${QUERY_PARAMS}"

    # 1. Создаём чистую временную базу из файлов
    psql "$DEV_URL" -q -c "DROP DATABASE IF EXISTS \"$STAGE_DB\";" >/dev/null
    python3 -u /usr/local/bin/restore.py "${BASE_URL}/${STAGE_DB}" "$FOLDER_PATH" >/dev/null

    cleanup() {
      psql "$DEV_URL" -q -c "DROP DATABASE IF EXISTS \"$STAGE_DB\";" >/dev/null 2>&1 || true
    }
    trap cleanup EXIT

    # 2. Генерируем SQL-миграцию через migra (--unsafe разрешает DROP/ALTER колонок и типов)
    # migra возвращает код 2, если есть отличия, и 0, если отличий нет — поэтому обрабатываем код возврата
    set +e
    DIFF_SQL=$(migra --unsafe "$TARGET_URL" "$STAGE_URL")
    MIGRA_EXIT=$?
    set -e

    if [ "$MIGRA_EXIT" -ne 0 ] && [ "$MIGRA_EXIT" -ne 2 ]; then
      echo "Error running migra (exit code $MIGRA_EXIT)" >&2
      exit "$MIGRA_EXIT"
    fi

    if [ -n "$OUT_FILE" ]; then
      printf "%s\n" "$DIFF_SQL" > "$OUT_FILE"
      echo "Migration script saved to: $OUT_FILE"
    else
      printf "%s\n" "$DIFF_SQL"
    fi
    ;;
  update)
    if [ "$#" -lt 2 ]; then
      echo "Usage: update <target_db_url> [sql_file_or_folder=/out]"
      exit 1
    fi
    TARGET_URL="$2"
    SOURCE_PATH="${3:-/out}"

    # Вариант 1: Передан готовый .sql файл миграции
    if [ -f "$SOURCE_PATH" ]; then
      echo "Applying migration file: $SOURCE_PATH..."
      exec psql "$TARGET_URL" -v ON_ERROR_STOP=1 --single-transaction -f "$SOURCE_PATH"
    fi

    # Вариант 2: Передана папка — генерируем diff через migra и применяем в одной транзакции
    BASE_URL=$(echo "$TARGET_URL" | sed -E 's|^([^?]+)/[^/?]+(\?.*)?$|\1|')
    QUERY_PARAMS=$(echo "$TARGET_URL" | sed -nE 's|^[^?]+(\?.*)$|\1|p')

    STAGE_DB="_migra_stage_tmp"
    STAGE_URL="${BASE_URL}/${STAGE_DB}${QUERY_PARAMS}"
    DEV_URL="${BASE_URL}/postgres${QUERY_PARAMS}"

    psql "$DEV_URL" -q -c "DROP DATABASE IF EXISTS \"$STAGE_DB\";" >/dev/null
    python3 -u /usr/local/bin/restore.py "${BASE_URL}/${STAGE_DB}" "$SOURCE_PATH" >/dev/null

    cleanup() {
      psql "$DEV_URL" -q -c "DROP DATABASE IF EXISTS \"$STAGE_DB\";" >/dev/null 2>&1 || true
    }
    trap cleanup EXIT

    set +e
    DIFF_SQL=$(migra --unsafe "$TARGET_URL" "$STAGE_URL")
    MIGRA_EXIT=$?
    set -e

    if [ "$MIGRA_EXIT" -ne 0 ] && [ "$MIGRA_EXIT" -ne 2 ]; then
      echo "Error running migra (exit code $MIGRA_EXIT)" >&2
      exit "$MIGRA_EXIT"
    fi

    if [ -z "$DIFF_SQL" ]; then
      echo "Database is already up to date. No changes required."
      exit 0
    fi

    echo "Applying generated changes to target database..."
    printf "%s\n" "$DIFF_SQL" | psql "$TARGET_URL" -v ON_ERROR_STOP=1 --single-transaction
    echo "Database updated successfully!"
    ;;
  *)
    exec "$@"
    ;;
esac
