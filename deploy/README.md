# Production on your own server

Single server (own machine or VM) with Docker Compose: the API behind Caddy, with
automatic HTTPS. Every step below was run end to end on 2026-12-22 with the domain
`localhost` (Caddy's local certificate instead of a public one); see "What was tested".

| File | Role |
|---|---|
| `docker-compose.yml` | The API container, hardened (read-only root, no capabilities, non-root user) |
| `deploy/docker-compose.prod.yml` | Production layer: Caddy on 80/443, the API no longer published on the host, restart policies, bounded logs |
| `deploy/Caddyfile` | HTTPS, HTTP→HTTPS redirect, 2 MiB body limit, security headers, no access log |
| `deploy/backup.sh` | Online backup of the SQLite databases, checked with `integrity_check` |
| `deploy/restore.sh` | Restore of one backup, with the right owner and permissions |

## 1. Server

- Linux x86_64 with Docker Engine and the Compose plugin (v2.24 or later, for `!reset`).
- At least 2 vCPU and 2 GB of RAM for the default rules detector. The optional FactCG
  image (`docker-compose.factcg.yml`) needs about 4 GB more and is not covered here.
- A DNS name (A/AAAA record) pointing to the server, for example `api.example.com.br`.
- Firewall: only 22 (SSH, restricted to your addresses), 80 and 443 open. Port 80 must
  stay open: the certificate authority uses it to validate the domain, and Caddy uses it
  to redirect to HTTPS.

## 2. Secrets (`.env`)

Clone the repository at the release or commit you intend to run, then:

```bash
cp .env.example .env
chmod 600 .env
```

Set these values in `.env` (never commit it):

| Variable | Value |
|---|---|
| `COMPOSE_FILE` | `docker-compose.yml:deploy/docker-compose.prod.yml` (every `docker compose` command then uses the production stack) |
| `ATTRACTOR_DOMAIN` | The public DNS name, e.g. `api.example.com.br` |
| `ATTRACTOR_ACME_EMAIL` | E-mail for certificate expiry notices |
| `ATTRACTOR_AUTH_MODE` | `api_key` |
| `ATTRACTOR_API_KEY_PEPPER`, `ATTRACTOR_API_KEYS_HMAC_SHA256` | See `docs/DOCKER.md`, "Prepare the environment" |
| `ATTRACTOR_AUDIT_HMAC_KEYS` | `k1:<64 hex chars>`, e.g. from `python -c "import secrets; print(secrets.token_hex(32))"` |
| `ATTRACTOR_AUDIT_HMAC_REQUIRED` | `true` |
| `ATTRACTOR_AUDIT_RETENTION_DAYS` | The retention period decided by the data controller, or empty (no automatic deletion) |

Keep the API keys, the pepper and the audit HMAC keys in a secret manager. The HMAC
keys must not be stored with the database backups.

## 3. First start

```bash
docker compose up -d --build
docker compose ps        # attractor "healthy", caddy "Up"
```

Caddy obtains the certificate in the first minute; `docker compose logs caddy` shows the
outcome. Then check from another machine:

```bash
curl -i https://api.example.com.br/health     # 200
curl -i https://api.example.com.br/ready      # 200 (503 if the audit database fails)
curl -i -X POST https://api.example.com.br/v1/check \
  -H 'content-type: application/json' -d '{}'  # 401 without a key
curl -i http://api.example.com.br/health      # 308 redirect to HTTPS
```

With a key (`Authorization: Bearer <key>`), `POST /v1/check` returns a verdict. The API
port 8000 is not published on the host: everything goes through Caddy.

## 4. Monitoring

A ready-made Prometheus, Alertmanager and probe stack for this server is in
[`observability/README.md`](observability/README.md).

- Liveness `GET /health` and readiness `GET /ready`, both without a key.
- `GET /metrics` (Prometheus, with a key): counts per route and status, latency
  histograms, audit write failures. Alert rules: `docker/observability/prometheus-alerts.yml`;
  proposed SLOs: `docs/observability/SLO-AND-ALERTS.md`.
- Logs: `docker compose logs -f attractor`. One JSON record per request, without bodies,
  claims, evidence, credentials or query strings. Each container keeps at most
  5 × 20 MB of logs.

## 5. Backup

```bash
deploy/backup.sh /srv/attractor-backups
```

- The copy is taken while the service runs (SQLite online backup) and checked with
  `PRAGMA integrity_check`. Files are written with mode 600 in a directory with mode 700.
- Schedule it (for example with cron, daily) and copy the backups off the server.
- Test a restore regularly: a backup that was never restored is not proven.

## 6. Restore

```bash
deploy/restore.sh /srv/attractor-backups/20261222T081723Z-audit.sqlite3
docker compose ps        # attractor becomes "healthy"
```

The script stops the API, checks the copy, writes it into the data volume owned by the
service user, removes stale WAL/SHM files and starts the API again. The integrity of
the restored trail can be checked with the same audit HMAC keys:

```bash
docker compose exec attractor python -c "from ayorai_attractor.audit_store import AuditTraceStore as S; print(S('/app/.attractor/audit.sqlite3').verify_all())"
```

## 7. Update and rollback

```bash
deploy/backup.sh /srv/attractor-backups        # always before an update
git fetch --tags && git checkout <release-tag-or-commit>
docker compose up -d --build
docker compose ps && curl -fsS https://api.example.com.br/ready
```

Rollback: `git checkout <previous-tag-or-commit>` and `docker compose up -d --build`.
If the update changed the database, restore the backup taken before it (section 6).
Run only tagged releases in production; a release is created by the maintainer.

## What was tested (2026-12-22)

On a Linux x86_64 machine, with `ATTRACTOR_DOMAIN=localhost` and throwaway keys:

- `/health` and `/ready` returned 200 through HTTPS, a request without a key 401, and
  `/v1/check` with a key a verdict;
- HTTP was redirected to HTTPS (308), and a 3 MB body was refused with 413 at the proxy;
- HSTS and `nosniff` were present, and port 8000 was not reachable on the host;
- `backup.sh` produced a copy that passed `integrity_check`;
- `restore.sh` restored it, the API came back healthy, and `verify_all()` returned
  `{'valid': 1, 'invalid': 0}`.

Not tested here: a public certificate (it needs a real domain and an open port 80) and
long-running load. The capacity measured on 2026-11-21 is in
`docs/benchmarks/CAPACITY-2026-11-21.md`.

## Automatic rehearsal

`scripts/deploy_rehearsal.sh` repeats sections 2, 3, 5 and 6 on a clean export of a
commit, with throwaway secrets and `ATTRACTOR_DOMAIN=localhost`. Every HTTPS check
verifies the certificate against Caddy's local CA. Backup and restore are tested
against a real loss: the data volume is removed, an empty API comes up (the trace
answers 404), then `restore.sh` brings the trace back and `verify_all()` must report no
invalid entry. The workflow `deploy-rehearsal.yml` runs it on every change to
`deploy/`, the image or `src/`, and on `main`. It needs the host ports 80 and 443 free:

```bash
bash scripts/deploy_rehearsal.sh            # HEAD; or a tag / commit
```

It still does not test a public certificate or long-running load.

## Dependency record (AGENTS.md §6.1)

Caddy: open source (Apache-2.0), maintained by the Caddy project (United States),
official Docker Hub image pinned by digest. It was chosen for automatic certificate
issuance and renewal with no extra service. Nginx (BSD-2-Clause) with certbot is the
alternative with the same role; it needs a separate renewal job.
