#!/usr/bin/env bash
# Restore one database copy made by deploy/backup.sh (deploy/README.md, "Restore").
#
#   deploy/restore.sh backups/20261222T081723Z-audit.sqlite3
#
# The target name comes from the file name (…-audit.sqlite3 -> audit.sqlite3). The API
# is stopped, the copy is checked with PRAGMA integrity_check, written into the data
# volume owned by the service user (the container runs as a non-root user and could not
# open a root-owned file), stale WAL/SHM files are removed, and the API is started again.
set -euo pipefail

source_file="${1:?usage: deploy/restore.sh <backup-file>}"
[ -f "$source_file" ] || { echo "no such file: $source_file"; exit 1; }
target="${source_file##*/}"
target="${target#*-}"
case "$target" in
  audit.sqlite3|verify-log.sqlite3) ;;
  *) echo "unexpected database name: $target"; exit 1 ;;
esac

compose=(docker compose)
"${compose[@]}" stop attractor
# Root with only the capabilities needed to place a file owned by the service user;
# the service itself keeps every capability dropped.
"${compose[@]}" run --rm --no-deps --user root --entrypoint sh \
  --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER \
  -v "$(cd "$(dirname "$source_file")" && pwd)/$(basename "$source_file"):/restore.sqlite3:ro" \
  attractor -c "
    set -eu
    python -c \"import sqlite3,sys; c=sqlite3.connect('file:/restore.sqlite3?mode=ro', uri=True); r=c.execute('PRAGMA integrity_check').fetchone()[0]; sys.exit(0 if r=='ok' else 'integrity_check failed: '+r)\"
    rm -f /app/.attractor/${target}-wal /app/.attractor/${target}-shm
    cp /restore.sqlite3 /app/.attractor/${target}
    chmod 600 /app/.attractor/${target}
    chown attractor:attractor /app/.attractor/${target}
  "
"${compose[@]}" start attractor
echo "restored ${target}; check: docker compose ps (the API should become healthy)"
