from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.pageindex_toolchain import build_pageindex_tree, search_pageindex_tree


async def _fake_md_content_to_tree(**kwargs):
    _ = kwargs
    return {
        "doc_name": "isis_doc",
        "structure": [
            {
                "title": "ISIS 配置",
                "node_id": "0001",
                "text": "isis 1\n is-level level-1\n network-entity 10.0000.0000.0001.00",
                "nodes": [
                    {
                        "title": "接口使能",
                        "node_id": "0002",
                        "text": "interface 10GE1/0/1\n isis enable 1",
                    }
                ],
            }
        ],
    }


def test_build_pageindex_tree_outputs_tree_artifacts_without_bm25(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manual_dir = tmp_path / "manuals"
    manual_dir.mkdir(parents=True, exist_ok=True)
    (manual_dir / "isis.md").write_text("# ISIS\n\n配置", encoding="utf-8")
    tree_dir = tmp_path / "data" / "pageindex" / "usg"

    monkeypatch.setattr(
        "src.pageindex_toolchain._load_pageindex_md_builder",
        lambda _: (_fake_md_content_to_tree, Path("/tmp/PageIndex")),
    )

    summary = build_pageindex_tree(manual_dir=manual_dir, tree_dir=tree_dir)

    assert summary["status"] == "ok"
    assert summary["node_count"] == 2
    assert (tree_dir / "manifest.json").exists()
    assert (tree_dir / "docs.json").exists()
    assert (tree_dir / "nodes.json").exists()
    assert not (tree_dir / "bm25.pkl").exists()

    docs = json.loads((tree_dir / "docs.json").read_text(encoding="utf-8"))
    assert docs[0]["source"] == "isis.md"


def test_search_pageindex_tree_runs_local_prefilter_without_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manual_dir = tmp_path / "manuals"
    manual_dir.mkdir(parents=True, exist_ok=True)
    (manual_dir / "isis.md").write_text("# ISIS\n\n配置", encoding="utf-8")
    tree_dir = tmp_path / "data" / "pageindex" / "usg"

    monkeypatch.setattr(
        "src.pageindex_toolchain._load_pageindex_md_builder",
        lambda _: (_fake_md_content_to_tree, Path("/tmp/PageIndex")),
    )
    build_pageindex_tree(manual_dir=manual_dir, tree_dir=tree_dir)

    result = search_pageindex_tree(
        tree_dir=tree_dir,
        query="USG ISIS 命令",
        topk=3,
        doc_topn=3,
    )

    assert result["mode"] == "native_model_local_prefilter"
    assert len(result["hits"]) == 2
    first = result["hits"][0]
    assert {"node_id", "path", "score", "snippet", "source"} <= set(first)
    assert "isis" in first["snippet"].lower() or "network-entity" in first["snippet"].lower()
    assert result["trace"]
