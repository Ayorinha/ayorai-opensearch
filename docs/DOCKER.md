# Docker deployment

The container runs as a dedicated unprivileged user. Docker Compose publishes the API only on the host loopback interface (127.0.0.1:8000), enables API-key authentication by default, and reads runtime settings from a local .env file.

## Prepare the environment

~~~bash
cp .env.example .env
~~~

Generate a high-entropy 32-byte pepper and store it securely. The printed value is a secret; do not commit it:

~~~bash
python -c "import secrets; print(secrets.token_hex(32))"
~~~

Generate an HMAC-SHA-256 digest for a high-entropy API key. Both the key and pepper are entered without echo; only the digest is printed:

~~~bash
python -c "import getpass, hashlib, hmac; key=getpass.getpass('API key: '); pepper=bytes.fromhex(getpass.getpass('32-byte pepper (64 hex chars): ')); print(hmac.new(pepper, key.encode('utf-8'), hashlib.sha256).hexdigest())"
~~~

Edit .env and set ATTRACTOR_API_KEY_PEPPER to the 64-character hex pepper and ATTRACTOR_API_KEYS_HMAC_SHA256 to the generated 64-character digest. Keep the pepper in a secret manager and restrict access to it separately from the digest list. Keep the raw API key in a secret manager and provide it to clients through a secure channel. Do not commit .env. The example file intentionally leaves the pepper and digest empty; with ATTRACTOR_AUTH_MODE=api_key, the application refuses to start until both are configured. For a deliberately isolated local development environment only, ATTRACTOR_AUTH_MODE can be set to off.

## Build and start

~~~bash
docker compose up --build -d
docker compose ps
docker compose exec attractor id
~~~

The container's user should not be root. The image declares a Docker HEALTHCHECK against the public /health endpoint. The endpoint remains unauthenticated so container health probes do not require a secret.

Verify that the host binding is local-only and that protected routes reject missing credentials:

~~~bash
curl -i http://127.0.0.1:8000/health
curl -i http://127.0.0.1:8000/v1/audit
~~~

The second command should receive HTTP 401 when API-key authentication is enabled. Send a configured key using Authorization: Bearer or X-API-Key. Do not put raw keys in URLs or logs.

## Audit trail: persistence, integrity and retention

Traces written by `POST /v1/audit` are stored in SQLite at `/app/.attractor/audit.sqlite3`. Docker Compose mounts the named volume `attractor-audit` there, so traces survive `docker compose down` and image rebuilds; `docker compose down -v` deletes them.

Two different HMAC secrets exist; do not confuse them:

| Purpose | Variables | Effect |
|---|---|---|
| API-key authentication | `ATTRACTOR_API_KEY_PEPPER`, `ATTRACTOR_API_KEYS_HMAC_SHA256` | Which bearer keys are accepted (section above) |
| Audit-trace integrity | `ATTRACTOR_AUDIT_HMAC_KEYS`, `ATTRACTOR_AUDIT_HMAC_REQUIRED` | A keyed MAC on every stored trace, so a writer of the SQLite file without the key cannot forge or downgrade traces |

Generate an audit HMAC key (32 bytes, hex) and set `ATTRACTOR_AUDIT_HMAC_KEYS=k1:<64 hex chars>` in `.env`; the first entry signs new traces and later entries only verify (rotation: prepend the new key, run `AuditTraceStore.reseal_with_active_key()`, check `verify_all()`, then retire the old key; see `docs/manual/05-operacao.md`). In production also set `ATTRACTOR_AUDIT_HMAC_REQUIRED=true`: the service then refuses to start without the keys, even with an empty database. When enabling HMAC on an existing store, seal the old traces once with `AuditTraceStore.seal_unsealed()` (see `docs/manual/05-operacao.md`). Keep the audit HMAC keys in a secret manager, separate from database backups.

Automatic retention is off by default. Set `ATTRACTOR_AUDIT_RETENTION_DAYS` to a whole number of days (1 to 36500) to delete older traces at startup and at most once per hour while the service writes; the period and its legal basis are the data controller's decision.

## Network and secret handling

- The 127.0.0.1 host binding prevents direct publication on all host interfaces. Do not change it to 0.0.0.0 unless exposure is intentional and protected by suitable network controls.
- The process inside the container listens on 0.0.0.0:8000 so Docker port forwarding can reach it; this does not expose the host port beyond the configured loopback binding.
- Keep .env out of version control and restrict access to the host and container runtime.
- The HMAC pepper should be protected separately from stored digest values. Rotating it requires regenerating all configured API-key digests.
- The health check only confirms process/API responsiveness; it does not prove dependency health or application correctness.

## Reverse proxy and forwarded client addresses

The image starts Uvicorn with `--proxy-headers`, but trusts forwarded headers only from the addresses listed in `FORWARDED_ALLOW_IPS`. Docker Compose defaults this variable to `127.0.0.1`, which does not automatically trust another container acting as a reverse proxy. Set it in the deployment `.env` to the exact proxy container address or a narrow CIDR on a network reserved for trusted proxies:

~~~bash
FORWARDED_ALLOW_IPS=172.30.0.10
~~~

Use only proxy addresses/networks controlled by the deployment. Do not set the value to `*` on an interface reachable by untrusted clients. The reverse proxy must overwrite or sanitize incoming `X-Forwarded-For` and `X-Forwarded-Proto` headers before forwarding requests. Do not treat client-supplied forwarding headers as trustworthy. If no reverse proxy is used, keep the default allowlist and do not rely on forwarded headers.

## Runtime access logging

The API emits one structured JSON access record per HTTP request through the application logger. Records include the request ID, method, route template, response status and duration; request bodies, claims, evidence excerpts, credentials and query strings are excluded. `ATTRACTOR_LOG_LEVEL` accepts `DEBUG`, `INFO` (default), `WARNING`, `ERROR` or `CRITICAL`. An unrecognized value prevents startup. The Docker command disables Uvicorn's default access logger so that the structured record is the single access-log line and query strings are not emitted by the server logger.

## Optional FactCG image (ADR-015)

`docker/Dockerfile.factcg` builds an image that can run the optional FactCG stance component of `/v1/check` and `/v2/audit` ([ADR-015](adr/ADR-015-factcg-optional-stance-component.md)). Compared with the default image, it:

- starts from the same pinned base image and the same hash-locked runtime (`docker/requirements.lock`);
- adds torch 2.14.0+cpu (`requirements-phase1b-torch-cpu.txt`, official CPU index) and the transformers stack (`docker/requirements-factcg.lock`, hash-locked, copied from the Phase 1b inference lock); `pip check` runs during the build;
- contains only the seven FactCG inference files at the pinned revision `0430e3509dbd28d2dff7a117c0eae25359ff3e80`, in `/opt/models/factcg`, read-only; the 5.2 GB training checkpoint of the model repository is never downloaded;
- checks the SHA-256 of every model file at build time and again when the model is loaded;
- runs offline (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`); the Hugging Face Hub is contacted only during the build.

The image **does not turn FactCG on** by itself: `ATTRACTOR_STANCE_BACKEND` stays `rules` until you set it. The Compose override does that:

```bash
docker compose -f docker-compose.yml -f docker-compose.factcg.yml up --build
```

All hardening of `docker-compose.yml` stays in force (loopback port, read-only root, no capabilities, no privilege gain). The override adds a 4 GB memory limit.

Operational notes, measured locally with synthetic inputs on CPU:
- the image is several GB larger than the default one;
- the first FactCG request loads and hashes the model (5 to 30 s locally, depending on disk cache);
- later requests take a fraction of a second per claim–passage pair;
- peak memory is about 1.8 GB.

Measure again in your own environment before setting SLOs.

`.github/workflows/docker-factcg.yml` builds the image and checks, with synthetic inputs:
- the image holds exactly the seven pinned files and has no fixable high or critical vulnerability (Grype);
- it runs as a non-root user, with a read-only root, no capabilities, no privilege gain and 4 GB of memory;
- with `--network none` it still loads the model and gives the same response as with a network;
- without the model files it answers 503, never a rule-only verdict;
- the same request gives the same response, and without `ATTRACTOR_STANCE_BACKEND` the default detector is used.

**Limits.** Building or running this image is an engineering step, not evidence of accuracy. The accuracy of the served path with FactCG has not been measured. FactCG is a third-party model (MIT) trained in English, and its training data have not been audited by this project. See ADR-015 §5.
