# 度数断行修复后的检索复测

沿用原有 50 道开发题，在新清洗批次上重新定位每条引文并计算页内偏移、页哈希和片段编号。结果是开发集检索指标，未经独立盲测或人工签核。未调用大模型。

| 检查项 | 关键词 | 混合检索 |
| --- | ---: | ---: |
| 前五条含目标页 | 31/36 | 36/36 |
| 前五条完整覆盖标注引文 | 29/36 | 36/36 |
| 首个正确页的平均倒数排名 MRR@5 | 0.6944 | 0.8134 |
| 资料不足题仍有候选 | 12/14 | 9/14 |
| 资料不足题触发生成限制 | 14/14 | 14/14 |
| 有引文的问题被拦截 | 0/36 | 0/36 |

两种方式在同一资料库上运行。混合检索覆盖 104 份资料的 1,848 页。命中引文需要原件、页文本哈希、页码和字符区间一致。14 道资料不足题包括 8 道询价和 6 道要求保证兼容的题。候选页只提供技术资料，不能作为交易或跨版本兼容性凭证。

[汇总与代码哈希](summary.json) · [逐题检索记录](results.jsonl) · [新评测包](../pilot_20261225_v3/README.md) · [历史结果](../retrieval_tfidf_v2/README.md) · [清洗记录](../../processing/cleaning_20261225T171130Z/degree-review.json)

从空目录恢复本版本资料库时，在仓库根目录依次运行以下命令。已有匹配的库和索引时仅需最后一行。旧版本应在相应提交上复现。

```bash
uv run python -m pipelines.deployment.snapshot restore
uv run python -m pipelines.retrieval
uv run --group collection python -m pipelines.evaluation.compare_retrieval
```
