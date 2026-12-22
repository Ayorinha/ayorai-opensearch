# Observability on your own server

Prometheus, Alertmanager, a blackbox prober and node-exporter, as a third Compose file
on top of the production stack (`deploy/README.md`). No secret is stored in these files:
keys are files on the server, under directories that git ignores.

On 2026-12-22 the configuration was checked with the official tools and the whole stack
ran with Docker Compose on a local machine (see "What was tested"). Nothing was deployed.

| File | Role |
|---|---|
| `docker-compose.observability.yml` | The monitoring services; UIs on `127.0.0.1` only |
| `prometheus.yml` | Scrape jobs: API `/metrics`, three probes, node-exporter, cAdvisor, the stack itself |
| `alerts-infra.yml` | Probe, runtime, host and monitoring alerts (15 rules) |
| `../../docker/observability/prometheus-alerts.yml` | Application alerts, unchanged (7 rules, `docs/observability/SLO-AND-ALERTS.md`) |
| `blackbox.yml` | Probe modules: readiness, public HTTPS with certificate, synthetic `/v1/check` |
| `alertmanager.yml` | Routing; no notification leaves the server until you add a receiver |
| `tests/alerts.test.yml` | Unit tests of the alerts (`promtool test rules`) |
| `../docker-compose.keyfile.yml` | Optional: scoped API keys (ADR-012), needed for single-scope monitoring keys |

## What is measured

| Area | Signal | Source |
|---|---|---|
| Availability | `/metrics` scrape (`up`), `/ready` from inside the network, `/health` from the public DNS name through Caddy | Prometheus, blackbox |
| TLS | Days until the public certificate expires | blackbox (`probe_ssl_earliest_cert_expiry`) |
| Latency | p95 of `/v1/check` and `/v2/audit`; duration of the synthetic check | `attractor_http_request_duration_seconds`, blackbox |
| HTTP errors | 5xx rate (503 excluded), 503 load shedding, 429 rate limiting | `attractor_http_requests_total` |
| Audit trail and keys | Failed trace writes; rejected key-file reloads | `attractor_audit_record_failures_total`, `attractor_api_keys_reload_failures_total` |
| Restarts | More than two process starts in 30 minutes | `attractor_process_start_time_seconds` |
| Host resources | CPU, available memory, free disk and its trend | node-exporter |
| Container resources | Memory of the API container against its limit | cAdvisor (optional profile) |
| Verification path | One synthetic `/v1/check` every 5 minutes, which must return a verdict | blackbox |

### FactCG (ADR-015)

The API exports no FactCG-specific metric, and `/ready` does not wait for the model to
load: that is a known gap, recorded in `docs/STATUS.md` as a maintainer decision (it
needs an amendment to ADR-015). With `ATTRACTOR_STANCE_BACKEND=factcg`, the stack covers
it indirectly:

- the synthetic `/v1/check` runs the model, including its first load (timeout 55 s).
  `AttractorCheckProbeFailing` fires if it fails for 15 minutes, `AttractorCheckProbeSlow`
  if it takes more than 10 s for 30 minutes;
- the latency alerts of `/v1/check` and `/v2/audit`;
- memory: `HostMemoryLow`, and `AttractorContainerMemoryHigh` with the cAdvisor profile.
  The model needs about 4 GB more than the rules detector;
- `AttractorRestarting` catches a process killed for lack of memory.

Model-level metrics (load state, inference time, model revision) would need a change to
the API. That is outside this configuration and is left to a separate decision.

## 1. Install

Prerequisite: the production stack of `deploy/README.md` is running.

```bash
# In .env, extend COMPOSE_FILE (one line):
COMPOSE_FILE=docker-compose.yml:deploy/docker-compose.prod.yml:deploy/docker-compose.keyfile.yml:deploy/observability/docker-compose.observability.yml
```

Leave out `deploy/docker-compose.keyfile.yml` if you keep the `ATTRACTOR_API_KEYS_HMAC_SHA256`
list (see step 2, option B).

## 2. Monitoring keys

Prometheus needs a key for `/metrics`, and the synthetic check needs a key for `/v1/check`.

**Option A (recommended): two single-scope keys (ADR-012).** The API then uses a key file
instead of the HMAC list, so move every existing key to the file first.

```bash
umask 077
python -c "import secrets; print(secrets.token_urlsafe(32))" > deploy/observability/secrets/metrics_api_key
python -c "import secrets; print(secrets.token_urlsafe(32))" > deploy/observability/secrets/probe_api_key
export ATTRACTOR_API_KEY_PEPPER=<the pepper from .env>   # in the shell only, not in history files
tr -d '\n' < deploy/observability/secrets/metrics_api_key | \
  python -m ayorai_attractor.api.keys new --id monitoring-metrics --scope metrics --file deploy/secrets/api-keys.json
tr -d '\n' < deploy/observability/secrets/probe_api_key | \
  python -m ayorai_attractor.api.keys new --id monitoring-probe --scope verify --file deploy/secrets/api-keys.json
```

Then, in `.env`, empty `ATTRACTOR_API_KEYS_HMAC_SHA256` (setting it together with the
key file is a startup error).

**Option B: HMAC list.** Add the two keys' digests to `ATTRACTOR_API_KEYS_HMAC_SHA256` as
in `docs/DOCKER.md`. This is simpler, but every key in that list has every scope.

**File permissions:** the monitoring containers run as `nobody` (65534), and the API as a
system user whose ID you can see with `docker compose run --rm --no-deps --entrypoint id attractor`.

```bash
sudo chown 65534:65534 deploy/observability/secrets/*_api_key
sudo chmod 400 deploy/observability/secrets/*_api_key
sudo chown <api uid>:<api gid> deploy/secrets/api-keys.json   # option A only
sudo chmod 400 deploy/secrets/api-keys.json
```

## 3. Configure

- **Public probe:**
  `cp deploy/observability/targets/public.yml.example deploy/observability/targets/public.yml`
  and set the public DNS name (the same as `ATTRACTOR_DOMAIN`). If the server cannot
  reach its own public address (no NAT hairpin), run that probe from another machine.
- **Retention:** Prometheus keeps 30 days by default; set `PROMETHEUS_RETENTION` in `.env`
  (for example `90d`) to change it.
- **Notifications:** add a receiver in `alertmanager.yml` (examples are in the file). Put
  passwords and webhook URLs in files under `deploy/observability/secrets/` and reference
  them with the `*_file` options, never inline.
- **Container metrics (optional):** `docker compose --profile containers up -d cadvisor`.
  cAdvisor reads the Docker socket. That read access exposes the configuration of every
  container, including environment variables, so enable it only if you accept that. Without
  it, the `cadvisor` scrape job shows as down; that is expected.

## 4. Start

```bash
docker compose up -d
docker compose ps        # prometheus, alertmanager, blackbox, node-exporter "Up"
```

The UIs listen on the server's loopback only. From your machine:

```bash
ssh -L 9090:127.0.0.1:9090 -L 9093:127.0.0.1:9093 <server>
# Prometheus: http://localhost:9090/targets   Alertmanager: http://localhost:9093
```

## 5. Validate

On any machine with the official binaries
([Prometheus](https://github.com/prometheus/prometheus/releases) and
[Alertmanager](https://github.com/prometheus/alertmanager/releases); check their `sha256sums.txt`):

```bash
promtool check rules deploy/observability/alerts-infra.yml docker/observability/prometheus-alerts.yml
promtool test rules deploy/observability/tests/alerts.test.yml
amtool check-config deploy/observability/alertmanager.yml
blackbox_exporter --config.file=deploy/observability/blackbox.yml --config.check
```

On the server, after starting:

1. **Targets:** at `/targets`, `ayorai-attractor`, `probe-ready`, `probe-check`, `node` and
   `monitoring` show as `UP` (`probe-public` too, once `targets/public.yml` exists).
2. **Probes:** the query `probe_success` returns 1 for every probe.
3. **Alert path:** stop the API (`docker compose stop attractor`). Within about 3 minutes
   `AttractorDown` and `AttractorNotReady` appear in Alertmanager. Start it again and the
   alerts resolve.

## Image pins

Every image is pinned by tag and digest (the official multi-platform index, read from the
registry on 2026-12-22). To update one, read the new digest and replace both:

```bash
docker buildx imagetools inspect prom/prometheus:<tag> --format '{{json .Manifest.Digest}}'
```

## What was tested (2026-12-22)

- **Configuration:** `promtool check config` and `check rules` (22 rules), `amtool
  check-config` and `blackbox_exporter --config.check` passed.
- **Alert unit tests:** `promtool test rules` passed 7 tests, covering both firing and
  not firing too early:
  - readiness, certificate, synthetic check, crash loop (and a single restart that must
    not alert), disk and API down.
- **Local run:** the official release binaries (Prometheus 3.17.0, Alertmanager 0.35.1,
  blackbox 0.30.0, node-exporter 1.13.1, checked against `sha256sums.txt`) were run with
  these files against a local API.
  - **API scrape:** the authenticated `/metrics` scrape was `UP`.
  - **Probes:** `/ready` returned `probe_success 1`. The synthetic `/v1/check` returned 200
    with a verdict. With a wrong key it returned 401 and `probe_success 0`.
  - **Rules:** all 22 rules were loaded and healthy.
  - **Alert path:** with the API stopped, `AttractorDown` and `AttractorNotReady` reached
    Alertmanager.
- **Single-scope keys:** the metrics key received 200 on `/metrics` and 403 on
  `/v1/check`; the probe key received the opposite.
- **Compose stack (pinned images):** the stack ran with `ATTRACTOR_DOMAIN=localhost`,
  key-file mode and throwaway keys. It comprised the API, Caddy, Prometheus,
  Alertmanager, blackbox, node-exporter and cAdvisor.
  - **Targets:** every target was `UP`. The 22 rules were healthy, and none fired while
    the system was healthy.
  - **Synthetic check:** `/v1/check` returned `probe_success 1`.
  - **Keys through Caddy:** a user key received 200 on `/v1/check` and 403 on `/metrics`.
    The metrics key received 403 on `/v1/check`.
  - **Alert path:** stopping the API raised `AttractorDown` and `AttractorNotReady` in
    Alertmanager, and both resolved after it started again.
- **Defects found and fixed in that run:**
  - the blackbox image runs as root, and root without capabilities cannot read a key
    file owned by 65534 with mode 400. The monitoring services now run as `65534:65534`;
  - `rslave` on the node-exporter mount fails where `/` is not a shared mount, so it was
    removed.
- **Not tested:**
  - per-container series from cAdvisor: it started and was scraped, but in this
    environment it did not label the containers by name, so `AttractorContainerMemoryHigh`
    is not verified;
  - the public probe against a real certificate;
  - notifications to a real receiver;
  - the FactCG image.

## Dependency record (AGENTS.md §6.1)

Prometheus, Alertmanager, blackbox exporter and node-exporter: Apache-2.0, Prometheus
project (CNCF). cAdvisor: Apache-2.0, Google. All official images. They were chosen
because the API already exports Prometheus metrics and the alert rules already exist in
that format. A hosted platform (Grafana Cloud, Datadog) would remove the operation work
but send metrics off the server.
