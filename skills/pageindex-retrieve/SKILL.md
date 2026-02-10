---
name: pageindex-retrieve
description: Use when running local PageIndex retrieval workflow with native skill-model reasoning, without BM25 or API keys.
---

# PageIndex Retrieve

此 skill 使用本地脚本进行候选预筛，不使用 BM25、不使用 API Key：

1. `python tools/pageindex_build.py ...`
2. `python tools/pageindex_search.py ...`
3. 读取 `artifacts/pageindex_results.json` 生成证据块

## 示例（USG ISIS）
```bash
python tools/pageindex_build.py \
  --chm-file ~/Downloads/HUAWEI_usg.chm \
  --out artifacts/pageindex_build.json

python tools/pageindex_search.py \
  --tree-dir data/pageindex/huawei_usg \
  --query "USG ISIS 命令 isis enable network-entity isis process is-level" \
  --topk 8 \
  --out artifacts/pageindex_results_isis.json
```

然后由 skill 原生模型读取 `artifacts/pageindex_results_isis.json` 做最终树推理与命令生成。
