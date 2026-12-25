#!/bin/sh
set -e

COMMAND="$1"
DB_URL="$2"

if [ -z "$DB_URL" ]; then
    echo "Usage: docker run --rm -v /path/to/dir:/out pg-ext [dump|restore] <postgresql://...>"
    exit 1
fi

case "$COMMAND" in
    dump)
        exec python3 /usr/local/bin/dump.py "$DB_URL" /out
        ;;
    restore)
        exec python3 /usr/local/bin/restore.py "$DB_URL" /out
        ;;
    *)
        echo "Error: Unknown command '$COMMAND'. Use 'dump' or 'restore'."
        exit 1
        ;;
esac
