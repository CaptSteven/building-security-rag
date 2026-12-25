# 十二份资料与五十题开发闭环

当前交付批次 pilot_20261225_v3。四类各3份，共12份39页，生成40个候选片段；其中21个超过长度软限制，27个需要布局复核。所有文件仍为候选，正式人工审核通过数为0。

50题种子保存在 data/metadata/evaluation/pilot-v1-seed.json，包含36道有引用题、8道指定资料不足以回答的价格题、6道无条件兼容性证据不足题。题目为待人工复核草案；有引用题均记录精确页码、清洗文本偏移、原文引述与候选片段ID。

在项目根目录运行：

```bash
uv run --group collection python -m pipelines.evaluation.pilot build --run-id 新的试验编号
uv run --group collection pytest -q
```

每次使用新编号。build 会校验PDF、清洗文件、行级映射与逐页哈希，复制输入清单和执行代码快照，建立独立试验SQLite，再运行当前关键词检索基线。它不修改来源清单、正式 library.sqlite3 或上线快照。已有试验目录拒绝覆盖。baseline 子命令仅用于已完成输入构建、尚无基线报告的批次；重做实验创建新批次。

输出：

- data/metadata/evaluation/<run_id>/：输入文档、页文本、题目、规则、种子快照与哈希清单。
- data/processed/chunks/<run_id>/candidates.jsonl：候选片段。
- database/sqlite/<run_id>/pilot.sqlite3：独立 documents/pages/chunks，表定义在 database/sqlite/pilot_schema.sql。
- reports/evaluation/<run_id>/：核验HTML、CSV、基线逐题结果、统计、图像抽查和失败题单。
- logs/evaluation/<run_id>/：当时的代码、SQL、检索器与锁文件快照。不可当作当前入口执行。

## 人工核验顺序

先打开 reports/evaluation/pilot_20261225_v3/review.html，对照PDF逐项核对型号版本、数字单位、参数条件和原文页码，再在 review-checklist.csv 填 reviewer、decision、notes。CSV仅是工作表，本版没有自动签核或发布功能，不会因填写表格而改变正式库状态。修改题目草案后重新建新批次，不改写历史日志。

旧批次 pilot_20261129_v2 曾对12份资料各抽查1页，记录位于 reports/evaluation/pilot_20261129_v2/inspection/observations.json；这不是39页全量人工审核。AP-20NB/NBR与AP-360B/BR为系列共用文档，必须区分列和供电类型。A8207-VE与Mk II归在同一型号家族，避免分到不同题组。

## 评测口径

基线在当前全库110份PDF上检索，未限于样本；top_k=5，文本层cleaned。页级Hit@5只检查来源资料与页码；证据覆盖再检查返回的1,300字符片段是否包含答案引述。MRR@5按第一条页级命中计算。36道有引用题构成分母，14道证据不足题单列，不用空引用算成功。

现有结果：31/36页级命中、29/36证据覆盖；14道证据不足题均返回候选。没有调用模型，没有测回答正确率或拒答正确率。draft标签和结果都待人确认，不作为正式论文成绩。

dev/heldout按型号家族分组，heldout为预留题组，不是开发者不可见的盲测。当前题目数量小、同一文档有多题，也不代表整个市场或全库准确率。下一轮先处理 failures.json 中7道证据未覆盖题，再修复复杂布局与补充正式评测题。

v1曾把所有带标记候选计作oversize；v2纠正为分别统计oversize与layout_review，产物内容一致。v1和v2均保留，以解释开发过程。
