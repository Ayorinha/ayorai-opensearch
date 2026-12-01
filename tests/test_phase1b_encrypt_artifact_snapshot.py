"""Synthetic-only regression tests for single-snapshot Phase 1b encryption."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import pytest

from scripts.benchmarks.phase1b import encrypt_artifact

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


def _metadata() -> dict[str, str]:
    return {
        "run_id": "synthetic-run",
        "split": "dev",
        "model_revision": "synthetic-model-revision",
        "shard_id": "dev-0000",
        "dataset_revision": "synthetic-dataset-revision",
        "code_sha": _CODE_SHA,
    }


def test_encrypt_cli_encrypts_the_exact_single_input_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = b'{"split":"dev","shard_id":"dev-0000","records":[{"id":"synthetic"}]}\n'
    source = tmp_path / "package.json"
    output = tmp_path / "private" / "package.json.aesgcm"
    source.write_bytes(payload)
    _set_key(monkeypatch)

    original_read_bytes = Path.read_bytes
    input_reads = 0

    def read_snapshot(path: Path) -> bytes:
        nonlocal input_reads
        if path == source:
            input_reads += 1
            return payload
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", read_snapshot)
    _run_encrypt_cli(monkeypatch, source, output)

    envelope = json.loads(output.read_text(encoding="utf-8"))
    assert input_reads == 1
    assert encrypt_artifact.decrypt_bytes(envelope, key=_KEY, aad_metadata=_metadata()) == payload


def test_encrypt_cli_rejects_a_replaced_non_dev_snapshot_before_writing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validated_payload = b'{"split":"dev","shard_id":"dev-0000","records":[]}\n'
    replacement_payload = b'{"split":"test","shard_id":"dev-0000","records":[]}\n'
    source = tmp_path / "package.json"
    output = tmp_path / "private" / "package.json.aesgcm"
    source.write_bytes(validated_payload)
    _set_key(monkeypatch)

    original_read_bytes = Path.read_bytes
    input_reads = 0

    def read_replaced_snapshot(path: Path) -> bytes:
        nonlocal input_reads
        if path == source:
            input_reads += 1
            return replacement_payload
        return original_read_bytes(path)

    # The on-disk file starts as DEV; this models a replacement between two path opens.
    # A check via read_text() followed by a second read_bytes() would encrypt the TEST bytes.
    monkeypatch.setattr(Path, "read_bytes", read_replaced_snapshot)

    with pytest.raises(ValueError, match="private package metadata"):
        _run_encrypt_cli(monkeypatch, source, output)

    assert input_reads == 1
    assert not output.exists()
