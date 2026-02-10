---
name: pageindex-retrieve
description: Use when local manuals should be retrieved with VectifyAI/PageIndex and skill-native model reasoning, without BM25 or API keys.
---

# PageIndex Retrieve（无 BM25）

## 目标
在 OpenCode 中通过本地脚本完成：
1. CHM/手册目录建树（PageIndex）
2. 本地脚本先做候选预筛，最终由 skill 原生模型做 tree reasoning
3. 输出 evidence blocks

## 固定脚本
- `tools/pageindex_build.py`
- `tools/pageindex_search.py`

## 流程
1. 若 tree 不存在，先 build。
2. 再 search，输出 `artifacts/pageindex_results*.json`（仅候选预筛结果）。
3. 仅基于 `hits[]` 生成证据，不得臆造。

## Build（CHM）
```bash
REPO_ROOT="$(git rev-parse --show-toplevel)"
python "$REPO_ROOT/tools/pageindex_build.py" \
  --chm-file ~/Downloads/HUAWEI_usg.chm \
  --tree-root "$REPO_ROOT/data/pageindex" \
  --extract-root "$REPO_ROOT/manuals/chm" \
  --cache-strategy stem \
  --out "$REPO_ROOT/artifacts/pageindex_build.json"
```

## Search（ISIS）
```bash
REPO_ROOT="$(git rev-parse --show-toplevel)"
python "$REPO_ROOT/tools/pageindex_search.py" \
  --tree-dir "$REPO_ROOT/data/pageindex/huawei_usg" \
  --query "USG ISIS 命令 isis enable network-entity isis process is-level" \
  --topk 8 \
  --out "$REPO_ROOT/artifacts/pageindex_results_isis.json"
```

## 输出格式
```json
{
  "query": "...",
  "mode": "native_model_local_prefilter",
  "hits": [
    {
      "node_id": "...",
      "path": ["..."],
      "score": 0.99,
      "snippet": "...",
      "source": "..."
    }
  ]
}
```

## Evidence Blocks
```text
[E1] source=<source> path=<A > B> score=<score>
<snippet>
```

`hits` 为空时停止命令生成，提示用户缩小 query 或检查手册来源。

## 说明
- 本 skill 不调用任何 API Key。
- `tools/pageindex_search.py` 只做本地候选预筛。
- 最终节点判断与命令生成由当前会话原生模型完成。
