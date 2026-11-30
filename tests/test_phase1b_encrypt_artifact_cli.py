"""Synthetic-only tests for atomic writes of encrypted Phase 1b shard artifacts."""

from __future__ import annotations

import base64
import json
import os
import stat
import sys
from pathlib import Path

import pytest

from scripts.benchmarks.phase1b import common, encrypt_artifact

_KEY = bytes(range(32))
_CODE_SHA = "a" * 40


def _run_encrypt_cli(
    monkeypatch: pytest.MonkeyPatch,
    input_path: Path,
    output_path: Path,
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "encrypt_artifact.py",
            "--input",
            str(input_path),
            "--output",
            str(output_path),
            "--run-id",
            "synthetic-run",
            "--model-revision",
            "synthetic-model-revision",
            "--shard-id",
            "dev-0000",
            "--dataset-revision",
            "synthetic-dataset-revision",
            "--code-sha",
            _CODE_SHA,
        ],
    )
    encrypt_artifact.main()


def _set_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "PHASE1B_ARTIFACT_ENCRYPTION_KEY",
        base64.b64encode(_KEY).decode("ascii"),
    )


def test_encrypt_cli_writes_decryptable_private_artifact_atomically(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = b'{"split":"dev","shard_id":"dev-0000","records":[]}\n'
    source = tmp_path / "package.json"
    output = tmp_path / "private" / "package.json.aesgcm"
    source.write_bytes(payload)
    _set_key(monkeypatch)

    _run_encrypt_cli(monkeypatch, source, output)

    envelope = json.loads(output.read_text(encoding="utf-8"))
    metadata = {
        "run_id": "synthetic-run",
        "split": "dev",
        "model_revision": "synthetic-model-revision",
        "shard_id": "dev-0000",
        "dataset_revision": "synthetic-dataset-revision",
        "code_sha": _CODE_SHA,
    }
    assert encrypt_artifact.decrypt_bytes(envelope, key=_KEY, aad_metadata=metadata) == payload
    assert capsys.readouterr().out == (
        '{"status": "encrypted", "split": "dev", "shard_id": "dev-0000"}\n'
    )
    assert list(output.parent.glob(f".{output.name}.*.tmp")) == []
    if os.name == "posix":
        assert stat.S_IMODE(output.stat().st_mode) == 0o600


def test_encrypt_cli_preserves_previous_artifact_when_atomic_replace_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "package.json"
    output = tmp_path / "private" / "package.json.aesgcm"
    source.write_text(
        '{"split":"dev","shard_id":"dev-0000","records":[]}\n',
        encoding="utf-8",
    )
    output.parent.mkdir(parents=True)
    previous = b"previous-complete-artifact"
    output.write_bytes(previous)
    _set_key(monkeypatch)

    def fail_replace(_source: Path, _destination: Path) -> None:
        raise OSError("synthetic replace failure")

    monkeypatch.setattr(common.os, "replace", fail_replace)

    with pytest.raises(OSError, match="synthetic replace failure"):
        _run_encrypt_cli(monkeypatch, source, output)

    assert output.read_bytes() == previous
    assert list(output.parent.glob(f".{output.name}.*.tmp")) == []


def test_encrypt_cli_rejects_non_dev_package_without_creating_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "package.json"
    output = tmp_path / "package.json.aesgcm"
    source.write_text(
        '{"split":"test","shard_id":"dev-0000","records":[]}\n',
        encoding="utf-8",
    )
    _set_key(monkeypatch)

    with pytest.raises(ValueError, match="private package metadata"):
        _run_encrypt_cli(monkeypatch, source, output)

    assert not output.exists()


def test_encrypt_cli_preserves_previous_artifact_when_file_fsync_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "package.json"
    output = tmp_path / "private" / "package.json.aesgcm"
    source.write_text(
        '{"split":"dev","shard_id":"dev-0000","records":[]}\\n',
        encoding="utf-8",
    )
    output.parent.mkdir(parents=True)
    previous = b"previous-complete-artifact"
    output.write_bytes(previous)
    _set_key(monkeypatch)

    def fail_fsync(_descriptor: int) -> None:
        raise OSError("synthetic file fsync failure")

    monkeypatch.setattr(common.os, "fsync", fail_fsync)

    with pytest.raises(OSError, match="synthetic file fsync failure"):
        _run_encrypt_cli(monkeypatch, source, output)

    assert output.read_bytes() == previous
    assert list(output.parent.glob(f".{output.name}.*.tmp")) == []
