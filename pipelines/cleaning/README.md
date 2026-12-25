# 逐页提取与保守清洗

在项目根目录执行；不需要模型密钥或 PostgreSQL。

```bash
# 生成新的处理批次（每次运行独立保存，终端输出 run_id）
uv run --group collection python -m pipelines.cleaning.process_library run
# 阅读新批次 reports/processing/<run_id>/README.md 与 quality.csv 后发布
uv run --group collection python -m pipelines.cleaning.process_library publish --run-id <run_id>
```

本次已发布 cleaning_20261225T171130Z，勿对同一批次重复发布。publish 会核验原件和产物哈希、逐页重放清洗规则和行级映射，备份来源清单、批次库和总库，再更新当前目录；已有非空备份时拒绝覆盖。

输入为已登记的 PDF 原件；pypdf 逐页提取到 data/interim/extracted/<run_id>/v1/，未清洗。清洗文本与 *.map.jsonl 单独保存到 data/processed/cleaned/<run_id>/。规则、输入快照、处理清单与 publication.json 在 data/metadata/processing/<run_id>/；日志和执行代码快照在 logs/processing/<run_id>/。旧产物保留。

规则 layout-checked-whitespace-v2 规范换行、BOM、控制字符和空白，不拼词、不补参数、不重排表格、不删除页眉页脚或页面、不做 OCR。每页保留来源 ID、页码、PDF 与文本哈希；映射为行级 Unicode 字符偏移（右端不含），不声称逐字符一一对应。

质量标记包括空白/图片页候选、稀疏文本、疑似黏词、短行碎片、替换字符、密集数字布局。标记可重叠，仅用于安排核验，不能当作错误数量。自动清洗不等于人工事实审核。

JSONL 必须按文件物理换行读取，使用 pipelines.jsonl.read_jsonl；不可用 str.splitlines()，因为合法 JSON 字符串可能包含 U+2028/U+2029/U+0085。相关回归测试覆盖这一情况。

## 度数断行复核

只处理数字分占两三行并以 ° 结尾的候选。同一页用 pypdf 的 layout 模式再提取一次，要求完整度数连续出现，同一行前或后至少五个去空白字符与候选上下文相符。仅删除匹配数字之间的换行。行映射记录 `join_split_degree`，页面标记 `degree_layout_checked`。未能确认的断行保留并标记 `split_degree_review`。发布时重放版面核对、映射与标记。

本轮 14 页共合并 26 个度数，见[逐项核对表](../../reports/processing/cleaning_20261225T171130Z/degree-review.json)。原始提取层保留断行。自动标记不能替代人工审阅，规则不用于没有度数符号的相邻表格数字。

发布新批次后运行 `uv run python -m pipelines.retrieval` 重建本机索引。核对资料总库后用 `uv run python -m pipelines.deployment.snapshot export` 更新部署快照。变更页的引用偏移和哈希应在新评测批次重算。
