#!/usr/bin/env python3
"""Download the artifacts of one GitHub Actions run, one at a time.

``actions/download-artifact`` with ``github-token`` fetches every matching artifact of
another run in parallel through the REST API. With the 248 encrypted parts of the
FactCG v2 DEV run, GitHub refuses that burst with its secondary rate limit, and the job
fails before any metric is computed (run 46274781419, two attempts). This module fetches
the same artifacts sequentially, waits and retries when GitHub asks it to, and checks
each archive before extracting it:

* the artifact belongs to the requested run, has not expired, and the count is exact;
* the zip bytes match the SHA-256 digest GitHub recorded at upload, when present;
* no member escapes the destination, is a link, or overwrites another member.

The GitHub token is sent to the REST API only, never to the storage URL GitHub
redirects to. Nothing is decrypted here: the artifacts stay encrypted until the
protected evaluation step.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import stat
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any

API_VERSION = "2022-11-28"
MAX_ATTEMPTS = 8
FIRST_WAIT_SECONDS = 60.0
MAX_WAIT_SECONDS = 600.0
PAUSE_SECONDS = 1.0
RETRYABLE_STATUS = {403, 429, 500, 502, 503, 504}

Response = tuple[int, Mapping[str, str], bytes]
Fetch = Callable[[str, Mapping[str, str]], Response]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def http_fetch(url: str, headers: Mapping[str, str]) -> Response:
    """GET without following redirects; HTTP errors are returned, not raised."""
    request = urllib.request.Request(url, headers=dict(headers), method="GET")
    try:
        with _OPENER.open(request, timeout=300) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers or {}), error.read()


def _is_rate_limited(status: int, headers: Mapping[str, str], body: bytes) -> bool:
    if status == 429:
        return True
    if status != 403:
        return False
    lowered = {key.lower(): value for key, value in headers.items()}
    return (
        "retry-after" in lowered
        or lowered.get("x-ratelimit-remaining") == "0"
        or b"rate limit" in body.lower()
    )


def _wait_seconds(attempt: int, headers: Mapping[str, str], now: float) -> float:
    lowered = {key.lower(): value for key, value in headers.items()}
    if lowered.get("retry-after", "").isdigit():
        return min(float(lowered["retry-after"]) + 1, MAX_WAIT_SECONDS)
    reset = lowered.get("x-ratelimit-reset", "")
    if lowered.get("x-ratelimit-remaining") == "0" and reset.isdigit():
        return min(max(float(reset) - now + 1, 1.0), MAX_WAIT_SECONDS)
    return min(FIRST_WAIT_SECONDS * 2**attempt, MAX_WAIT_SECONDS)


def fetch_with_retry(
    fetch: Fetch,
    url: str,
    headers: Mapping[str, str],
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.time,
) -> Response:
    """Fetch ``url``, waiting and retrying on rate limits, 5xx and network errors."""
    for attempt in range(MAX_ATTEMPTS):
        try:
            status, response_headers, body = fetch(url, headers)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt == MAX_ATTEMPTS - 1:
                raise SystemExit(f"network error after {MAX_ATTEMPTS} attempts: {error}") from error
            sleep(_wait_seconds(attempt, {}, clock()))
            continue
        retry = status >= 500 or _is_rate_limited(status, response_headers, body)
        if not retry or status not in RETRYABLE_STATUS:
            return status, response_headers, body
        if attempt == MAX_ATTEMPTS - 1:
            break
        wait = _wait_seconds(attempt, response_headers, clock())
        print(f"HTTP {status}; waiting {wait:.0f}s before retry {attempt + 2}", file=sys.stderr)
        sleep(wait)
    raise SystemExit(f"GitHub kept refusing after {MAX_ATTEMPTS} attempts (HTTP {status})")


def _api_headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": API_VERSION,
        "User-Agent": "phase1b-run-artifacts",
    }


def list_artifacts(
    fetch: Fetch, api: str, repository: str, run_id: str, token: str, **retry: Any
) -> list[dict[str, Any]]:
    artifacts: list[dict[str, Any]] = []
    page = 1
    while True:
        url = f"{api}/repos/{repository}/actions/runs/{run_id}/artifacts?per_page=100&page={page}"
        status, _, body = fetch_with_retry(fetch, url, _api_headers(token), **retry)
        if status != 200:
            raise SystemExit(f"listing the artifacts of run {run_id} failed: HTTP {status}")
        data = json.loads(body)
        batch = data.get("artifacts", [])
        artifacts.extend(batch)
        if not batch or len(artifacts) >= int(data.get("total_count", 0)):
            return artifacts
        page += 1


def select_artifacts(
    artifacts: list[dict[str, Any]],
    run_id: str,
    *,
    name: str | None,
    prefix: str | None,
    expect: int,
) -> list[dict[str, Any]]:
    if (name is None) == (prefix is None):
        raise SystemExit("give exactly one of --name or --prefix")
    chosen = [
        artifact
        for artifact in artifacts
        if (artifact["name"] == name if name is not None else artifact["name"].startswith(prefix))
    ]
    names = [artifact["name"] for artifact in chosen]
    if len(names) != len(set(names)):
        raise SystemExit("the run has duplicate artifact names")
    if len(chosen) != expect:
        raise SystemExit(f"expected {expect} artifact(s), found {len(chosen)}")
    for artifact in chosen:
        if str((artifact.get("workflow_run") or {}).get("id")) != str(run_id):
            raise SystemExit(f"artifact {artifact['name']} does not belong to run {run_id}")
        if artifact.get("expired"):
            raise SystemExit(f"artifact {artifact['name']} has expired")
    return sorted(chosen, key=lambda artifact: artifact["name"])


def verify_digest(artifact: Mapping[str, Any], data: bytes) -> None:
    digest = artifact.get("digest")
    if not digest:
        return
    algorithm, _, expected = str(digest).partition(":")
    if algorithm != "sha256" or hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f"artifact {artifact['name']} does not match its recorded digest")


def safe_extract(data: bytes, destination: Path, written: set[Path]) -> list[Path]:
    """Extract a zip into ``destination``; refuse escapes, links and overwrites."""
    root = destination.resolve()
    extracted = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            relative = PurePosixPath(member.filename)
            if relative.is_absolute() or ".." in relative.parts or "\\" in member.filename:
                raise SystemExit(f"unsafe path in artifact: {member.filename!r}")
            if stat.S_ISLNK(member.external_attr >> 16):
                raise SystemExit(f"link in artifact: {member.filename!r}")
            target = (root / Path(*relative.parts)).resolve()
            if root not in target.parents:
                raise SystemExit(f"unsafe path in artifact: {member.filename!r}")
            if target in written or target.exists():
                raise SystemExit(f"artifact member would overwrite a file: {member.filename!r}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
            written.add(target)
            extracted.append(target)
    return extracted


def download(
    *,
    repository: str,
    run_id: str,
    token: str,
    destination: Path,
    name: str | None = None,
    prefix: str | None = None,
    expect: int,
    api: str = "https://api.github.com",
    fetch: Fetch = http_fetch,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.time,
) -> list[Path]:
    if not run_id.isdigit():
        raise SystemExit("run id must be numeric")
    retry = {"sleep": sleep, "clock": clock}
    chosen = select_artifacts(
        list_artifacts(fetch, api, repository, run_id, token, **retry),
        run_id,
        name=name,
        prefix=prefix,
        expect=expect,
    )
    destination.mkdir(parents=True, exist_ok=True)
    written: set[Path] = set()
    files: list[Path] = []
    for index, artifact in enumerate(chosen):
        url = f"{api}/repos/{repository}/actions/artifacts/{artifact['id']}/zip"
        status, headers, body = fetch_with_retry(fetch, url, _api_headers(token), **retry)
        if status in (301, 302, 303, 307, 308):
            location = {key.lower(): value for key, value in headers.items()}.get("location")
            if not location or not location.startswith("https://"):
                raise SystemExit(f"unexpected redirect for artifact {artifact['name']}")
            # The storage URL is pre-signed: the GitHub token is not sent there.
            status, _, body = fetch_with_retry(
                fetch, location, {"User-Agent": "phase1b-run-artifacts"}, **retry
            )
        if status != 200:
            raise SystemExit(f"download of artifact {artifact['name']} failed: HTTP {status}")
        verify_digest(artifact, body)
        files.extend(safe_extract(body, destination, written))
        print(f"downloaded {index + 1}/{len(chosen)}: {artifact['name']}", file=sys.stderr)
        if index + 1 < len(chosen):
            sleep(PAUSE_SECONDS)
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-id", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name")
    group.add_argument("--prefix")
    parser.add_argument("--expect", required=True, type=int)
    parser.add_argument("--dest", required=True, type=Path)
    args = parser.parse_args()
    files = download(
        repository=os.environ["GITHUB_REPOSITORY"],
        run_id=args.run_id,
        token=os.environ["GH_TOKEN"],
        destination=args.dest,
        name=args.name,
        prefix=args.prefix,
        expect=args.expect,
        api=os.environ.get("GITHUB_API_URL", "https://api.github.com"),
    )
    print(json.dumps({"run_id": args.run_id, "artifacts": args.expect, "files": len(files)}))


if __name__ == "__main__":
    main()
