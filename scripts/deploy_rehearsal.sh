#!/usr/bin/env bash
# End-to-end rehearsal of the single-server production stack (deploy/README.md).
#
#   scripts/deploy_rehearsal.sh [git-ref]        (default: HEAD)
#
# Exports the commit with `git archive` into a temporary directory (a clean checkout:
# no local .env, keys or databases are touched), writes a throwaway .env exactly as
# deploy/README.md §2 describes, with ATTRACTOR_DOMAIN=localhost (Caddy's local CA
# instead of a public certificate), and then checks, through HTTPS with that CA:
#
#   * §3: /health and /ready 200, a request without a key 401, /v1/check with a key
#     answers a verdict, HTTP redirects to HTTPS (308), a body over 2 MiB is refused at
#     the edge (413), HSTS / nosniff / no-referrer present and no Server header, and
#     the API port 8000 is not published on the host;
#   * §5-§6: a trace written through POST /v1/audit survives deploy/backup.sh and
#     deploy/restore.sh, the API becomes healthy again, the trace is read back and
#     AuditTraceStore.verify_all() reports no invalid entry.
#
# Needs Docker Engine with the Compose plugin (v2.24+), curl, git and python3, and the
# host ports 80 and 443 free. Everything it creates (containers, volumes, network,
# temporary directory) is removed on exit. Secrets are generated per run and never
# printed.
set -euo pipefail

ref="${1:-HEAD}"
repo="$(git rev-parse --show-toplevel)"
work="$(mktemp -d)"
# deploy/backup.sh and deploy/restore.sh run plain `docker compose`; the project name
# comes from the environment so they address this stack, as on a real server.
export COMPOSE_PROJECT_NAME="attractor-rehearsal-$$"
project="$COMPOSE_PROJECT_NAME"
compose=(docker compose)

cleanup() {
  status=$?
  if [ "$status" -ne 0 ] && [ -d "$work/src" ]; then
    (cd "$work/src" && "${compose[@]}" logs --no-color --tail 80) >&2 || true
  fi
  (cd "$work/src" 2>/dev/null && "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1) || true
  rm -rf "$work"
  exit "$status"
}
trap cleanup EXIT

pass() { printf 'PASS  %s\n' "$*"; }
fail() { printf 'FAIL  %s\n' "$*" >&2; exit 1; }

mkdir -p "$work/src"
git -C "$repo" archive "$ref" | tar -x -C "$work/src"
cd "$work/src"
echo "rehearsal of $(git -C "$repo" rev-parse --short "$ref") in $work/src"

# Throwaway secrets (deploy/README.md §2, docs/DOCKER.md "Prepare the environment").
api_key="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
python3 - "$api_key" > .env <<'PY'
import hashlib
import hmac
import secrets
import sys

pepper = secrets.token_hex(32)
digest = hmac.new(bytes.fromhex(pepper), sys.argv[1].encode(), hashlib.sha256).hexdigest()
print("COMPOSE_FILE=docker-compose.yml:deploy/docker-compose.prod.yml")
print("ATTRACTOR_DOMAIN=localhost")
print("ATTRACTOR_ACME_EMAIL=rehearsal@example.invalid")
print("ATTRACTOR_PROVIDER=mock")
print("ATTRACTOR_AUTH_MODE=api_key")
print(f"ATTRACTOR_API_KEY_PEPPER={pepper}")
print(f"ATTRACTOR_API_KEYS_HMAC_SHA256={digest}")
print(f"ATTRACTOR_AUDIT_HMAC_KEYS=k1:{secrets.token_hex(32)}")
print("ATTRACTOR_AUDIT_HMAC_REQUIRED=true")
print("ATTRACTOR_AUDIT_RETENTION_DAYS=")
PY
chmod 600 .env

wait_healthy() {
  for _ in $(seq 1 90); do
    cid="$("${compose[@]}" ps -q attractor)"
    if [ -n "$cid" ] && [ "$(docker inspect -f '{{.State.Health.Status}}' "$cid")" = healthy ]; then
      return 0
    fi
    sleep 2
  done
  fail "attractor did not become healthy"
}

# The stack publishes 80 and 443 on the host. A busy port would fail later with a
# Docker bind error; wait a little for it to free, then fail naming the listener.
ports_busy() {
  python3 - <<'PYP'
import socket, sys
for port in (80, 443):
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", port)) == 0:
            sys.exit(0)
sys.exit(1)
PYP
}
for _ in $(seq 1 30); do ports_busy || break; sleep 2; done
if ports_busy; then
  (ss -ltnp '( sport = :80 or sport = :443 )' || true) >&2
  fail "host ports 80/443 are in use; free them before the rehearsal"
fi

"${compose[@]}" up -d --build --quiet-pull
wait_healthy
pass "stack up: attractor healthy"

# Caddy's local root CA, so every HTTPS check below verifies the certificate chain.
ca="$work/caddy-root.crt"
for _ in $(seq 1 30); do
  "${compose[@]}" exec -T caddy cat /data/caddy/pki/authorities/local/root.crt > "$ca" 2>/dev/null && break
  sleep 2
done
[ -s "$ca" ] || fail "Caddy local CA not found"
https=(curl -sS --cacert "$ca" --max-time 20)
for _ in $(seq 1 30); do
  "${https[@]}" -o /dev/null https://localhost/health 2>/dev/null && break
  sleep 2
done

code() { "${https[@]}" -o /dev/null -w '%{http_code}' "$@"; }
auth=(-H "Authorization: Bearer ${api_key}")

[ "$(code https://localhost/health)" = 200 ] || fail "/health over HTTPS"
pass "/health 200 over HTTPS (certificate verified)"
[ "$(code https://localhost/ready)" = 200 ] || fail "/ready"
pass "/ready 200"
[ "$(code -X POST -H 'content-type: application/json' -d '{}' https://localhost/v1/check)" = 401 ] \
  || fail "/v1/check without a key"
pass "/v1/check without a key 401"

check_body='{"claims":["A receita foi de 40 milhoes em 2024."],"documents":[{"id":"d1","text":"A receita foi de 40 milhoes em 2024."}]}'
check="$("${https[@]}" "${auth[@]}" -H 'content-type: application/json' -d "$check_body" \
  -w '\n%{http_code}' https://localhost/v1/check)"
[ "${check##*$'\n'}" = 200 ] || fail "/v1/check with a key: ${check##*$'\n'}"
printf '%s' "${check%$'\n'*}" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["results"][0]["verdict"], d' \
  || fail "/v1/check answer has no verdict"
pass "/v1/check with a key 200 with a verdict"

redirect="$(curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' --max-time 20 http://localhost/health)"
case "$redirect" in "308 https://localhost/health") ;; *) fail "HTTP redirect: $redirect" ;; esac
pass "HTTP -> HTTPS 308"

big="$work/big.json"
python3 -c 'import sys; sys.stdout.write("{\"query\":\"" + "a" * (3 * 1024 * 1024) + "\"}")' > "$big"
[ "$(code "${auth[@]}" -H 'content-type: application/json' --data-binary @"$big" https://localhost/v1/audit)" = 413 ] \
  || fail "3 MB body not refused"
pass "3 MB body 413 at the edge"

headers="$("${https[@]}" -D - -o /dev/null https://localhost/health | tr -d '\r')"
grep -qi '^strict-transport-security: max-age=31536000' <<<"$headers" || fail "HSTS missing"
grep -qi '^x-content-type-options: nosniff' <<<"$headers" || fail "nosniff missing"
grep -qi '^referrer-policy: no-referrer' <<<"$headers" || fail "Referrer-Policy missing"
! grep -qi '^server:' <<<"$headers" || fail "Server header present"
pass "HSTS, nosniff and no-referrer present; no Server header"

if curl -sS -o /dev/null --max-time 5 http://127.0.0.1:8000/health 2>/dev/null; then
  fail "API port 8000 reachable on the host"
fi
bindings="$(docker inspect -f '{{json .NetworkSettings.Ports}}' "$("${compose[@]}" ps -q attractor)")"
python3 -c 'import json,sys; p=json.loads(sys.argv[1]) or {}; assert not any(p.values()), p' "$bindings" \
  || fail "port 8000 published on the host: $bindings"
pass "API port 8000 not published on the host"

# Backup and restore (§5-§6) with a real trace in the database.
trace="$("${https[@]}" "${auth[@]}" -H 'content-type: application/json' \
  -d '{"query":"ensaio de restauracao"}' https://localhost/v1/audit \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["trace_id"])')"
[ -n "$trace" ] || fail "no trace_id from /v1/audit"
[ "$(code "${auth[@]}" "https://localhost/v1/audit/${trace}")" = 200 ] || fail "trace not readable"
pass "trace ${trace:0:12}... recorded"

bash deploy/backup.sh "$work/backups" >/dev/null
backup="$(find "$work/backups" -name '*-audit.sqlite3' | head -1)"
[ -n "$backup" ] || fail "backup.sh made no audit copy"
[ "$(stat -c %a "$backup")" = 600 ] && [ "$(stat -c %a "$work/backups")" = 700 ] \
  || fail "backup permissions"
pass "backup.sh: $(basename "$backup"), mode 600 in a 700 directory"

# Disaster: the data volume is lost. An empty API comes up, the trace is gone (404),
# and the backup brings it back.
"${compose[@]}" rm -sf attractor >/dev/null
docker volume rm "${project}_attractor-audit" >/dev/null
"${compose[@]}" up -d attractor >/dev/null
wait_healthy
for _ in $(seq 1 30); do
  [ "$(code https://localhost/ready 2>/dev/null)" = 200 ] && break
  sleep 2
done
[ "$(code "${auth[@]}" "https://localhost/v1/audit/${trace}")" = 404 ] || fail "trace still present after losing the volume"
pass "data volume lost: empty API, trace 404"
bash deploy/restore.sh "$backup" >/dev/null
wait_healthy
for _ in $(seq 1 30); do
  [ "$(code https://localhost/ready 2>/dev/null)" = 200 ] && break
  sleep 2
done
[ "$(code https://localhost/ready)" = 200 ] || fail "/ready after restore"
[ "$(code "${auth[@]}" "https://localhost/v1/audit/${trace}")" = 200 ] || fail "trace lost after restore"
pass "restore.sh: API healthy again and the trace is read back"

result="$("${compose[@]}" exec -T attractor python -c \
  "import json; from ayorai_attractor.audit_store import AuditTraceStore as S; print(json.dumps(S('/app/.attractor/audit.sqlite3').verify_all()))")"
python3 -c 'import json,sys; r=json.loads(sys.argv[1]); assert r["invalid"] == 0 and r["valid"] >= 1, r' "$result" \
  || fail "verify_all after restore: $result"
pass "verify_all after restore: $result"

echo "ALL DEPLOY CHECKS PASSED"
