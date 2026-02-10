from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pageindex_toolchain import search_pageindex_tree


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Search local PageIndex trees with local prefilter "
            "(no BM25, no API key)."
        )
    )
    parser.add_argument("--tree-dir", required=True, help="Directory containing docs.json/nodes.json/trees/")
    parser.add_argument("--query", required=True, help="Search query")
    parser.add_argument("--topk", type=int, default=8)
    parser.add_argument(
        "--doc-topn",
        type=int,
        default=5,
        help="How many documents to run tree search on",
    )
    parser.add_argument(
        "--out",
        default="artifacts/pageindex_results.json",
        help="Result JSON output path",
    )
    args = parser.parse_args()

    try:
        result = search_pageindex_tree(
            tree_dir=Path(args.tree_dir),
            query=args.query,
            topk=args.topk,
            doc_topn=args.doc_topn,
        )
    except Exception as exc:  # pragma: no cover - CLI guard
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
