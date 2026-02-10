from __future__ import annotations

from pathlib import Path

import pytest

from src.chm_extract import resolve_manual_input, source_cache_key


def test_source_cache_key_stem_strategy() -> None:
    key = source_cache_key(Path("/tmp/HUAWEI_usg V8.5.chm"), strategy="stem")
    assert key == "huawei_usg-v8-5"


def test_source_cache_key_hash_strategy(tmp_path: Path) -> None:
    chm_file = tmp_path / "HUAWEI_usg.chm"
    chm_file.write_bytes(b"test")
    key = source_cache_key(chm_file, strategy="hash")
    assert key.startswith("huawei_usg-")


def test_resolve_manual_input_requires_exactly_one_source(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="exactly one"):
        resolve_manual_input(
            manual_dir=tmp_path / "manuals",
            chm_file=tmp_path / "doc.chm",
            extract_root=tmp_path / "manuals" / "chm",
        )
