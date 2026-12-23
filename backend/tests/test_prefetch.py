"""Model files are checked against pinned checksums (Phase 20)."""

import hashlib
from pathlib import Path

from app.prefetch import verify

SNAPSHOT = "models--Org--model/snapshots/abc123"


def _cache(tmp_path: Path, content: bytes) -> Path:
    folder = tmp_path / SNAPSHOT / "onnx"
    folder.mkdir(parents=True)
    (folder / "model.onnx").write_bytes(content)
    return tmp_path


def _pinned(content: bytes) -> dict:
    return {SNAPSHOT: {"onnx/model.onnx": hashlib.sha256(content).hexdigest()}}


def test_matching_files_pass(tmp_path: Path) -> None:
    assert verify(_cache(tmp_path, b"weights"), _pinned(b"weights")) == []


def test_a_changed_file_fails(tmp_path: Path) -> None:
    assert verify(_cache(tmp_path, b"tampered"), _pinned(b"weights")) == [
        f"different: {SNAPSHOT}/onnx/model.onnx"
    ]


def test_an_unpinned_or_missing_file_fails(tmp_path: Path) -> None:
    cache = _cache(tmp_path, b"weights")
    (cache / SNAPSHOT / "extra.json").write_text("{}")
    pinned = _pinned(b"weights")
    pinned[SNAPSHOT]["tokenizer.json"] = "0" * 64
    assert sorted(verify(cache, pinned)) == [
        f"missing: {SNAPSHOT}/tokenizer.json",
        f"not pinned: {SNAPSHOT}/extra.json",
    ]
