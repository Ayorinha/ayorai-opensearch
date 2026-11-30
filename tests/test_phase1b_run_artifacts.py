"""Sequential, verified download of another run's artifacts (run_artifacts.py)."""

from __future__ import annotations

import hashlib
import io
import json
import stat
import zipfile
from pathlib import Path

import pytest

from scripts.benchmarks.phase1b import run_artifacts

API = "https://api.example.test"
REPO = "owner/repo"
RUN = "123"
TOKEN = "test-token"


def _zip(members: dict[str, bytes], *, link: str | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
        if link:
            info = zipfile.ZipInfo(link)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, "/etc/passwd")
    return buffer.getvalue()


def _artifact(index: int, name: str, data: bytes, *, run: str = RUN, digest: bool = True) -> dict:
    artifact = {
        "id": index,
        "name": name,
        "expired": False,
        "workflow_run": {"id": int(run)},
    }
    if digest:
        artifact["digest"] = "sha256:" + hashlib.sha256(data).hexdigest()
    return artifact


class FakeGitHub:
    """Serves a run's artifact list and zips; the zip URL redirects to storage."""

    def __init__(self, artifacts: list[tuple[dict, bytes]], *, failures: dict | None = None):
        self.artifacts = artifacts
        self.failures = dict(failures or {})
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url, headers):
        self.calls.append((url, dict(headers)))
        if self.failures.get(url):
            self.failures[url] -= 1
            body = b'{"message": "You have exceeded a secondary rate limit."}'
            return 403, {"Content-Type": "application/json"}, body
        if "/artifacts?" in url:
            page = int(url.rsplit("page=", 1)[1])
            items = [a for a, _ in self.artifacts]
            batch = items[(page - 1) * 100 : page * 100]
            return 200, {}, json.dumps({"total_count": len(items), "artifacts": batch}).encode()
        if url.endswith("/zip"):
            artifact_id = int(url.split("/")[-2])
            return 302, {"Location": f"https://storage.example.test/blob/{artifact_id}?sig=x"}, b""
        if url.startswith("https://storage.example.test/blob/"):
            artifact_id = int(url.split("/")[-1].split("?")[0])
            return 200, {}, next(data for a, data in self.artifacts if a["id"] == artifact_id)
        raise AssertionError(url)


def _download(fake, tmp_path: Path, sleeps: list | None = None, **kwargs):
    recorded = [] if sleeps is None else sleeps
    return run_artifacts.download(
        repository=REPO,
        run_id=RUN,
        token=TOKEN,
        destination=tmp_path / "out",
        api=API,
        fetch=fake,
        sleep=recorded.append,
        clock=lambda: 0.0,
        **kwargs,
    )


def _parts(count: int) -> list[tuple[dict, bytes]]:
    served = []
    for index in range(count):
        data = _zip({f"part-{index:03d}.json": json.dumps({"part": index}).encode()})
        served.append((_artifact(index + 1, f"enc-{index:03d}", data), data))
    return served


def test_downloads_every_part_one_at_a_time_across_pages(tmp_path) -> None:
    served = _parts(248) + [(_artifact(999, "other", b"x"), b"x")]
    fake = FakeGitHub(served)
    files = _download(fake, tmp_path, prefix="enc-", expect=248)
    assert len(files) == 248
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        f"part-{i:03d}.json" for i in range(248)
    ]
    zip_calls = [url for url, _ in fake.calls if url.endswith("/zip")]
    assert len(zip_calls) == 248 and len(set(zip_calls)) == 248
    assert sum("/artifacts?" in url for url, _ in fake.calls) == 3  # 249 artifacts, 3 pages


def test_token_goes_to_the_api_only_never_to_storage(tmp_path) -> None:
    fake = FakeGitHub(_parts(2))
    _download(fake, tmp_path, prefix="enc-", expect=2)
    for url, headers in fake.calls:
        if url.startswith(API):
            assert headers["Authorization"] == f"Bearer {TOKEN}"
        else:
            assert "Authorization" not in headers
            assert TOKEN not in json.dumps(headers)


def test_waits_and_retries_on_the_secondary_rate_limit(tmp_path) -> None:
    served = _parts(3)
    url = f"{API}/repos/{REPO}/actions/artifacts/2/zip"
    fake = FakeGitHub(served, failures={url: 2})
    sleeps: list[float] = []
    files = _download(fake, tmp_path, sleeps, prefix="enc-", expect=3)
    assert len(files) == 3
    waits = [s for s in sleeps if s != run_artifacts.PAUSE_SECONDS]
    assert waits == [60.0, 120.0]  # exponential back-off, at least a minute


def test_honours_retry_after() -> None:
    answers = iter([(429, {"Retry-After": "7"}, b""), (200, {}, b"ok")])
    sleeps: list[float] = []
    status, _, body = run_artifacts.fetch_with_retry(
        lambda url, headers: next(answers), "u", {}, sleep=sleeps.append, clock=lambda: 0.0
    )
    assert (status, body, sleeps) == (200, b"ok", [8.0])


def test_gives_up_after_the_maximum_attempts() -> None:
    sleeps: list[float] = []
    with pytest.raises(SystemExit, match="kept refusing"):
        run_artifacts.fetch_with_retry(
            lambda url, headers: (502, {}, b""), "u", {}, sleep=sleeps.append, clock=lambda: 0.0
        )
    assert len(sleeps) == run_artifacts.MAX_ATTEMPTS - 1
    assert max(sleeps) == run_artifacts.MAX_WAIT_SECONDS


def test_a_plain_forbidden_is_not_retried() -> None:
    status, _, _ = run_artifacts.fetch_with_retry(
        lambda url, headers: (403, {}, b'{"message": "Resource not accessible"}'),
        "u",
        {},
        sleep=lambda s: pytest.fail("must not wait"),
    )
    assert status == 403


def test_refuses_a_wrong_count(tmp_path) -> None:
    with pytest.raises(SystemExit, match="expected 248 artifact"):
        _download(FakeGitHub(_parts(247)), tmp_path, prefix="enc-", expect=248)


def test_refuses_an_artifact_of_another_run(tmp_path) -> None:
    data = _zip({"a.json": b"{}"})
    fake = FakeGitHub([(_artifact(1, "enc-000", data, run="999"), data)])
    with pytest.raises(SystemExit, match="does not belong to run"):
        _download(fake, tmp_path, prefix="enc-", expect=1)


def test_refuses_an_expired_artifact(tmp_path) -> None:
    data = _zip({"a.json": b"{}"})
    artifact = _artifact(1, "gold", data) | {"expired": True}
    with pytest.raises(SystemExit, match="expired"):
        _download(FakeGitHub([(artifact, data)]), tmp_path, name="gold", expect=1)


def test_refuses_bytes_that_do_not_match_the_recorded_digest(tmp_path) -> None:
    data = _zip({"a.json": b"{}"})
    artifact = _artifact(1, "gold", data) | {"digest": "sha256:" + "0" * 64}
    with pytest.raises(SystemExit, match="digest"):
        _download(FakeGitHub([(artifact, data)]), tmp_path, name="gold", expect=1)


@pytest.mark.parametrize("member", ["../escape.json", "/abs.json", "a/../../x.json"])
def test_refuses_paths_that_leave_the_destination(tmp_path, member) -> None:
    data = _zip({member: b"{}"})
    with pytest.raises(SystemExit, match="unsafe path"):
        _download(FakeGitHub([(_artifact(1, "gold", data), data)]), tmp_path, name="gold", expect=1)
    assert not (tmp_path / "escape.json").exists()


def test_refuses_links(tmp_path) -> None:
    data = _zip({}, link="evil.json")
    with pytest.raises(SystemExit, match="link"):
        _download(FakeGitHub([(_artifact(1, "gold", data), data)]), tmp_path, name="gold", expect=1)


def test_refuses_two_parts_writing_the_same_file(tmp_path) -> None:
    first = _zip({"same.json": b"1"})
    second = _zip({"same.json": b"2"})
    fake = FakeGitHub(
        [(_artifact(1, "enc-a", first), first), (_artifact(2, "enc-b", second), second)]
    )
    with pytest.raises(SystemExit, match="overwrite"):
        _download(fake, tmp_path, prefix="enc-", expect=2)


def test_name_selects_one_artifact_exactly(tmp_path) -> None:
    gold = _zip({"phase1b-dev-gold-label-cache.json": b"{}"})
    other = _zip({"x.json": b"{}"})
    fake = FakeGitHub([(_artifact(1, "gold", gold), gold), (_artifact(2, "gold-2", other), other)])
    files = _download(fake, tmp_path, name="gold", expect=1)
    assert [f.name for f in files] == ["phase1b-dev-gold-label-cache.json"]


def test_rejects_a_non_numeric_run_id(tmp_path) -> None:
    with pytest.raises(SystemExit, match="numeric"):
        run_artifacts.download(
            repository=REPO,
            run_id="1;rm",
            token=TOKEN,
            destination=tmp_path,
            name="x",
            expect=1,
            fetch=lambda u, h: pytest.fail("no request"),
        )
