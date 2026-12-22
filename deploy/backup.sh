#!/usr/bin/env bash
# Consistent backup of the API's SQLite databases (audit trail and, when enabled, the
# verification log), taken while the service runs (deploy/README.md, "Backup").
#
#   deploy/backup.sh [destination-directory]     (default: ./backups)
#
# Uses SQLite's online backup API inside the running container, checks the copy with
# PRAGMA integrity_check, then moves it to the host. The HMAC keys are NOT in the copy:
# keep them in the secret manager, separate from the backups.
set -euo pipefail

# Compose files come from COMPOSE_FILE (set in .env, deploy/README.md), so this script
# uses the same stack as every other command.
compose=(docker compose)
dest="${1:-./backups}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$dest"
chmod 700 "$dest"

# The copy is written inside the data volume (the container root is read-only and /tmp
# is small), checked, copied out and removed.
"${compose[@]}" exec -T attractor python - "$stamp" <<'PY'
import sqlite3
import sys
from pathlib import Path

stamp = sys.argv[1]
data = Path("/app/.attractor")
done = 0
for source in sorted(data.glob("*.sqlite3")):
    target = data / f".backup-{stamp}-{source.name}"
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    with dst:
        src.backup(dst)
    status = dst.execute("PRAGMA integrity_check").fetchone()[0]
    src.close()
    dst.close()
    if status != "ok":
        target.unlink()
        raise SystemExit(f"integrity_check failed for {source.name}")
    done += 1
print(f"backed_up={done}")
PY

container="$("${compose[@]}" ps -q attractor)"
for name in $("${compose[@]}" exec -T attractor sh -c "cd /app/.attractor && ls .backup-${stamp}-* 2>/dev/null || true"); do
  docker cp "${container}:/app/.attractor/${name}" "${dest}/${name#.backup-}"
  "${compose[@]}" exec -T attractor rm -f "/app/.attractor/${name}"
  chmod 600 "${dest}/${name#.backup-}"
done
ls -l "$dest" | grep "$stamp" || { echo "no database copied"; exit 1; }
