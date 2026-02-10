from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import hashlib
from html import unescape
import importlib
import json
import os
from pathlib import Path
import re
import sys
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _slug(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9_]+", "-", value.lower()).strip("-")
    return normalized or "manual"


def _safe_read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _snippet(text: str, max_chars: int = 260) -> str:
    single_line = " ".join(str(text).split())
    if len(single_line) <= max_chars:
        return single_line
    return single_line[: max_chars - 3] + "..."


def _doc_id(source: str) -> str:
    return hashlib.sha1(source.encode("utf-8")).hexdigest()[:12]


def _ensure_markdown_heading(text: str, source: str) -> str:
    if re.search(r"(?m)^\s*#{1,6}\s+\S+", text):
        return text
    title = Path(source).stem.replace("_", " ").strip() or "Document"
    return f"# {title}\n\n{text}"


def _html_to_markdown(html: str) -> str:
    # Minimal converter for offline/manual usage.
    text = re.sub(r"(?is)<script.*?>.*?</script>", "", html)
    text = re.sub(r"(?is)<style.*?>.*?</style>", "", text)

    for level in range(6, 0, -1):
        pattern = re.compile(rf"(?is)<h{level}[^>]*>(.*?)</h{level}>")
        text = pattern.sub(
            lambda m: "\n" + ("#" * level) + " " + _strip_tags(m.group(1)).strip() + "\n",
            text,
        )

    text = re.sub(r"(?is)<br\s*/?>", "\n", text)
    text = re.sub(r"(?is)</p>", "\n\n", text)
    text = re.sub(r"(?is)<li[^>]*>", "\n- ", text)
    text = _strip_tags(text)
    text = unescape(text)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _strip_tags(html: str) -> str:
    return re.sub(r"(?is)<[^>]+>", "", html)


def _iter_manual_docs(
    manual_dir: Path,
    include_glob: str | None = None,
    max_docs: int | None = None,
) -> list[tuple[str, str]]:
    docs: list[tuple[str, str]] = []

    md_files = sorted(manual_dir.rglob("*.md"))
    if include_glob:
        md_files = [path for path in md_files if path.match(include_glob)]

    for path in md_files:
        rel = str(path.relative_to(manual_dir))
        docs.append((rel, _safe_read_text(path)))
        if max_docs and len(docs) >= max_docs:
            return docs

    if docs:
        return docs

    html_files = sorted(manual_dir.rglob("*.htm")) + sorted(manual_dir.rglob("*.html"))
    if include_glob:
        html_files = [path for path in html_files if path.match(include_glob)]

    for path in html_files:
        rel = str(path.relative_to(manual_dir).with_suffix(".md"))
        html = path.read_text(encoding="utf-8", errors="ignore")
        docs.append((rel, _html_to_markdown(html)))
        if max_docs and len(docs) >= max_docs:
            break
    return docs


def _default_pageindex_repo() -> Path | None:
    env = os.getenv("PAGEINDEX_REPO")
    if env:
        return Path(env).expanduser().resolve()
    repo_root = Path(__file__).resolve().parent.parent
    sibling = (repo_root.parent / "PageIndex").resolve()
    if sibling.exists():
        return sibling
    return None


def _load_pageindex_md_builder(pageindex_repo: Path | None):
    repo = pageindex_repo or _default_pageindex_repo()
    if not repo:
        raise FileNotFoundError(
            "未找到 VectifyAI/PageIndex 仓库。请通过 --pageindex-repo 或 PAGEINDEX_REPO 指定路径。"
        )
    repo = repo.expanduser().resolve()
    module_path = repo / "pageindex" / "page_index_md.py"
    if not module_path.exists():
        raise FileNotFoundError(f"无效的 PageIndex 仓库路径: {repo}")

    for name in list(sys.modules.keys()):
        if name == "pageindex" or name.startswith("pageindex."):
            del sys.modules[name]
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))

    module = importlib.import_module("pageindex.page_index_md")
    if not hasattr(module, "md_content_to_tree"):
        raise RuntimeError("PageIndex 模块缺少 `md_content_to_tree`")
    return module.md_content_to_tree, repo


def _flatten_tree_nodes(
    doc_id: str,
    source: str,
    tree_payload: dict[str, Any],
) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    structure = tree_payload.get("structure", [])
    if not isinstance(structure, list):
        return nodes

    def walk(node: dict[str, Any], path_titles: list[str]) -> None:
        title = str(node.get("title") or "").strip() or "Untitled"
        local_node_id = str(node.get("node_id") or "")
        path = path_titles + [title]
        text = str(node.get("text") or "")
        if not local_node_id:
            local_node_id = str(len(nodes)).zfill(4)
        global_node_id = f"{doc_id}:{local_node_id}"

        nodes.append(
            {
                "node_id": global_node_id,
                "doc_id": doc_id,
                "local_node_id": local_node_id,
                "path": path,
                "source": source,
                "title": title,
                "line_num": int(node.get("line_num") or 0),
                "text": text,
                "snippet": _snippet(text) if text else _snippet(" > ".join(path)),
            }
        )

        child_nodes = node.get("nodes") or []
        if isinstance(child_nodes, list):
            for child in child_nodes:
                if isinstance(child, dict):
                    walk(child, path)

    for root in structure:
        if isinstance(root, dict):
            walk(root, [])
    return nodes


def build_pageindex_tree(
    manual_dir: Path,
    tree_dir: Path,
    *,
    pageindex_repo: Path | None = None,
    include_glob: str | None = None,
    max_docs: int | None = None,
    model: str = "gpt-4o-2024-11-20",
) -> dict[str, Any]:
    manual_root = Path(manual_dir).expanduser().resolve()
    tree_root = Path(tree_dir).expanduser().resolve()
    if not manual_root.exists():
        raise FileNotFoundError(f"manual_dir not found: {manual_root}")

    docs = _iter_manual_docs(manual_root, include_glob=include_glob, max_docs=max_docs)
    if not docs:
        raise ValueError(f"No markdown/html files found in {manual_root}")

    md_content_to_tree, repo_used = _load_pageindex_md_builder(pageindex_repo)
    tree_root.mkdir(parents=True, exist_ok=True)
    trees_root = tree_root / "trees"
    trees_root.mkdir(parents=True, exist_ok=True)

    all_nodes: list[dict[str, Any]] = []
    doc_records: list[dict[str, Any]] = []

    for source, text in docs:
        doc_id = _doc_id(source)
        markdown_text = _ensure_markdown_heading(text, source)
        tree_payload = asyncio.run(
            md_content_to_tree(
                markdown_content=markdown_text,
                if_thinning=False,
                min_token_threshold=5000,
                if_add_node_summary="no",
                summary_token_threshold=200,
                model=model,
                if_add_doc_description="no",
                if_add_node_text="yes",
                if_add_node_id="yes",
                doc_name=Path(source).stem,
            )
        )
        tree_file = trees_root / f"{doc_id}.json"
        tree_file.write_text(
            json.dumps(tree_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        nodes = _flatten_tree_nodes(doc_id, source, tree_payload)
        all_nodes.extend(nodes)

        top_titles: list[str] = []
        for item in tree_payload.get("structure", [])[:6]:
            if isinstance(item, dict) and item.get("title"):
                top_titles.append(str(item["title"]))

        doc_records.append(
            {
                "doc_id": doc_id,
                "source": source,
                "top_titles": top_titles,
                "tree_file": str(tree_file.relative_to(tree_root)),
                "node_count": len(nodes),
            }
        )

    if not all_nodes:
        raise ValueError(f"PageIndex generated no nodes from {manual_root}")

    (tree_root / "nodes.json").write_text(
        json.dumps(all_nodes, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (tree_root / "docs.json").write_text(
        json.dumps(doc_records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    generated_at = _utc_now_iso()
    summary: dict[str, Any] = {
        "status": "ok",
        "manual_dir": str(manual_root),
        "tree_dir": str(tree_root),
        "pageindex_repo": str(repo_used),
        "file_count": len(docs),
        "node_count": len(all_nodes),
        "generated_at": generated_at,
    }
    (tree_root / "manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary


def _simple_keyword_doc_fallback(query: str, docs: list[dict[str, Any]], topn: int) -> list[str]:
    scored: list[tuple[float, str]] = [
        (_score_doc_for_query(query, doc), str(doc.get("doc_id"))) for doc in docs
    ]
    scored.sort(key=lambda x: x[0], reverse=True)
    return [doc_id for score, doc_id in scored[:topn] if score > 0] or [
        str(doc.get("doc_id")) for doc in docs[:topn]
    ]


def _simple_keyword_node_fallback(
    query: str,
    doc_id: str,
    nodes: list[dict[str, Any]],
    topm: int = 5,
) -> list[str]:
    scored: list[tuple[float, str]] = []
    for node in nodes:
        if str(node.get("doc_id")) != doc_id:
            continue
        score = _score_node_for_query(query, node)
        scored.append((score, str(node.get("local_node_id"))))
    scored.sort(key=lambda x: x[0], reverse=True)
    if any(score > 0 for score, _ in scored):
        return [nid for score, nid in scored[:topm] if score > 0]
    return [nid for _, nid in scored[:topm]]


def _score_doc_for_query(query: str, doc: dict[str, Any]) -> float:
    query_terms = {t for t in re.findall(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]+", query.lower()) if t}
    source = str(doc.get("source") or "").lower()
    titles = " ".join(str(x).lower() for x in doc.get("top_titles", []))
    combined = source + " " + titles
    score = 0.0
    for term in query_terms:
        if term and term in combined:
            score += 1.0
    if any(k in source for k in ("cfg", "command", "命令", "配置")):
        score += 1.5
    if "alarm" in source and any(k in query.lower() for k in ("命令", "配置", "command", "cfg")):
        score -= 1.5
    return score


def _score_node_for_query(query: str, node: dict[str, Any]) -> float:
    query_terms = {t for t in re.findall(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]+", query.lower()) if t}
    text = " ".join(
        [
            str(node.get("title") or "").lower(),
            str(node.get("text") or "").lower(),
            " ".join(str(p).lower() for p in node.get("path", [])),
        ]
    )
    score = 0.0
    for term in query_terms:
        if term and term in text:
            score += 1.0
    if "alarm" in str(node.get("source") or "").lower() and any(
        k in query.lower() for k in ("命令", "配置", "command", "cfg")
    ):
        score -= 1.0
    return score


def search_pageindex_tree(
    tree_dir: Path,
    query: str,
    topk: int = 8,
    *,
    doc_topn: int = 5,
) -> dict[str, Any]:
    if not query or not query.strip():
        raise ValueError("query cannot be empty")

    tree_root = Path(tree_dir).expanduser().resolve()
    docs_path = tree_root / "docs.json"
    nodes_path = tree_root / "nodes.json"
    if not docs_path.exists() or not nodes_path.exists():
        raise FileNotFoundError(f"tree artifacts not found in {tree_root}")

    docs = json.loads(docs_path.read_text(encoding="utf-8"))
    nodes = json.loads(nodes_path.read_text(encoding="utf-8"))
    if not isinstance(docs, list) or not isinstance(nodes, list):
        raise RuntimeError("docs.json or nodes.json format invalid")
    if not nodes:
        return {"query": query, "mode": "native_model_local_prefilter", "hits": []}

    trace: list[dict[str, Any]] = []
    doc_scored = [
        {
            "doc_id": str(doc.get("doc_id")),
            "source": str(doc.get("source")),
            "score": round(_score_doc_for_query(query, doc), 6),
        }
        for doc in docs
    ]
    doc_scored.sort(key=lambda x: x["score"], reverse=True)
    selected_doc_ids = [x["doc_id"] for x in doc_scored[:doc_topn] if x["score"] > 0]
    if not selected_doc_ids:
        selected_doc_ids = _simple_keyword_doc_fallback(query, docs, topn=doc_topn)
    trace.append(
        {
            "stage": "doc_prefilter",
            "thinking": "本地关键词预筛，供 skill 原生模型进一步判断",
            "selected_doc_ids": selected_doc_ids,
            "top_docs": doc_scored[: min(10, len(doc_scored))],
        }
    )

    selected_doc_ids = selected_doc_ids[:doc_topn]
    if not selected_doc_ids:
        selected_doc_ids = _simple_keyword_doc_fallback(query, docs, topn=doc_topn)

    node_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for node in nodes:
        key = (str(node.get("doc_id")), str(node.get("local_node_id")))
        node_lookup[key] = node

    docs_map = {str(doc.get("doc_id")): doc for doc in docs}

    hits: list[dict[str, Any]] = []
    seen: set[str] = set()

    node_candidates: list[dict[str, Any]] = []
    for doc_rank, doc_id in enumerate(selected_doc_ids):
        doc_meta = docs_map.get(doc_id)
        if not doc_meta:
            continue
        local_ids = _simple_keyword_node_fallback(query, doc_id, nodes, topm=max(topk * 2, 8))
        trace.append(
            {
                "stage": "node_prefilter",
                "doc_id": doc_id,
                "source": doc_meta.get("source"),
                "node_list": local_ids,
            }
        )
        doc_score = next((d["score"] for d in doc_scored if d["doc_id"] == doc_id), 0.0)
        for local_id in local_ids:
            node = node_lookup.get((doc_id, str(local_id)))
            if not node:
                continue
            node_score = _score_node_for_query(query, node)
            final_score = node_score + (doc_score * 0.1) - (doc_rank * 0.01)
            node_candidates.append(
                {
                    "node": node,
                    "score": round(final_score, 6),
                }
            )

    node_candidates.sort(key=lambda x: x["score"], reverse=True)
    for item in node_candidates:
        node = item["node"]
        node_id = str(node.get("node_id"))
        if not node_id or node_id in seen:
            continue
        seen.add(node_id)
        hits.append(
            {
                "node_id": node_id,
                "path": node.get("path", []),
                "score": item["score"],
                "snippet": _snippet(node.get("text") or node.get("snippet") or ""),
                "source": node.get("source"),
            }
        )
        if len(hits) >= topk:
            break

    return {
        "query": query,
        "mode": "native_model_local_prefilter",
        "hits": hits[:topk],
        "trace": trace,
        "next_step": "请由 skill 原生模型基于 hits/trace 做最终树推理与命令生成",
    }
