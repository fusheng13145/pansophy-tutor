# 评测工具与数据集（T7.2 / T7.3）

本目录是检索问答评测与图谱标注的统一工具包，不进入运行时 `app` 链路：不触达模型、HTTP 或 Neo4j，全部判分与统计为纯函数或显式注入。口径以《评测方案与数据集规划.md》为准；`python -m eval` 为唯一入口。

## 1. 逐域对照与设计取舍

对照蓝本 `evaluation/evaluate.py`、`evaluation/retrieval-hit-eval.py` 与 `calibration/kg-annotation-4178.md`，按“从零新建”重排本目录：

| 关注点 | 蓝本做法 | 本目录设计 | 取舍理由 |
| --- | --- | --- | --- |
| 评测入口 | 两个脚本分别测问答与检索，指标函数各自实现 | 单一 `python -m eval`，`check / run / merge / sample / stats` 子命令 | 指标只保留一份（`scorer.py`），避免两套口径漂移 |
| 调用目标 | 后端 `/api`，需登录 + CSRF；或直连 RAG 8002 | 引擎内部 `/api/v1/rag/ask`，返回 answer / sources / hits | 评测不需要鉴权态；后端 `/api/v1/chat` 属多轮 + SSE，留给 T7.1 HTTP 端到端 |
| 数据集结构 | `qa-set.json` 单文件分组，60 题多课程 | `qa_dataset.jsonl` 单行一题，字段显式校验，含题型 `knowledge / refusal` | 便于逐题 diff、指纹复现与拒答题单列统计 |
| 判分 | 关键词命中 + 拒答词表 + 可选 LLM judge | 复用 `scorer.py`；知识题按覆盖/召回，拒答题按“是否诚实拒答”单独计分 | 拒答不应混入覆盖率；语义判分依赖模型额度，登记为后置项 T6.15 |
| 报告 | 单表汇总 + 结论模板 | 汇总表 + 分域覆盖表 + 口径说明；每轮记录数据集指纹与分布 | 支撑按知识域核对覆盖，结果可复现 |
| 标注 | Markdown 全量 59+55 条，三列判定 | CSV 批次 + 域×粒度分层抽样（200+90）+ 多数票 + Wilson 区间 + Fleiss κ | 全量标注成本高；抽样需可复现并给出精度，κ 补充一致度证据 |
| 标注统计 | 准确率 = ✓/总数，任一人 ✗ 进复核 | 三人多数票，`△` 不计正确，无多数进仲裁，κ 与准确率分列 | 与 docs §2.1 冻结口径一致，避免单人否决即扣分 |

## 2. 目录结构

| 文件 | 职责 |
| --- | --- |
| `dataset.py` | 评测集读取、字段/题型校验、可评测性判断、指纹与分布/质量提示 |
| `client.py` | 引擎问答客户端，信封协议转扁平结构，错误归一 |
| `runner.py` | 逐题调用、知识题/拒答题分流判分、汇总、JSON 与 Markdown 报告 |
| `scorer.py` | 判分内核：`coverage / recall_at_k / refused / traceable` |
| `annotation.py` | 候选校验、去重、域×粒度抽样、批次 CSV、多数票与 κ/区间统计 |
| `survey.py` | 满意度回收表校验、M-3 与分题 / 分角色汇总、Markdown 报告 |
| `stats.py` | Wilson 区间与 Fleiss κ 共用统计内核 |
| `__main__.py` | 统一 CLI |
| `qa_dataset.jsonl` | 问答评测集（21 题：19 知识题 + 2 拒答题） |
| `kg_annotation_guide.md` | 标注操作说明（抽样、判定边界、仲裁、回流） |
| `kg_annotation_template.csv` | 标注批次空表（列结构冻结） |
| `satisfaction_template.csv` | 满意度回收空表（列结构与 `docs/满意度问卷模板.md` 对应） |

## 3. 评测集

| 字段 | 含义 |
| --- | --- |
| `id` | 题目编号；拒答题用 `CN-R##` |
| `course` | 归属课程（首版固定「计算机网络」） |
| `domain` | 知识域（体系结构 / 物理层 / 数据链路层 / 网络层 / 传输层 / 应用层）；拒答题固定 `课程外` |
| `difficulty` | `easy / medium / hard` |
| `category` | `knowledge`（按要点覆盖判分）/ `refusal`（按诚实拒答判分） |
| `question` | 自然语言提问 |
| `reference_answer` | 知识题参考答案要点；拒答题写明预期行为 |
| `keywords` | 客观判分要点；知识题须被参考答案 100% 覆盖 |
| `reference_status` | `verified` 可判分；`pending` 不得作为基准 |
| `evidence_section` | 教材章节 / 小节 / 图表，拒答题标注语料范围外 |
| `note` | 依据出处与复核说明 |

当前分布：体系结构 3、物理层 3、数据链路层 3、网络层 3、传输层 4、应用层 3，课程外拒答 2；难度 easy 6 / medium 12 / hard 3。参考答案依据教材《计算机网络》第八版（谢希仁）正文，教材正本授权到位后按同节复核替换。

## 4. 指标口径

| 字段 | 口径 |
| --- | --- |
| `coverage` | 知识题答案命中要点关键词数 / 要点总数（答案要点完整度，客观近似） |
| `recall_at_k` | 知识题关键词在 Top-k 召回片段中的覆盖率（检索信号，不计入答案正确率） |
| `refused_rate` | 全部答案中声明「课程资料中未找到相关依据」的比例 |
| `refusal_accuracy` | 拒答题中按预期拒答的比例（答对即 `refused=true`） |
| `traceable_rate` | 答案携带来源且每条含 `doc` / `source` 标识的比例 |
| `by_domain` | 知识域题数与覆盖率；`课程外` 不参与覆盖率 |
| `satisfaction` | M-3：总体评分 4 分及以上问卷数 / 有效问卷数（T7.4） |

规则化命中不等同人工判定的答案正确；语义级判定（LLM-as-judge）列为 T6.15 后置项，接入前报告不填该列。指标为结题待验证目标，取得实测值前不宣称达标。

## 5. CLI

```powershell
Set-Location pansophy-engine
.venv\Scripts\python.exe -m eval check                     # 校验数据集与分布，不联网
.venv\Scripts\python.exe -m eval run --course-id 1 --tag baseline
.venv\Scripts\python.exe -m eval merge eval/results/run-a.json eval/results/run-b.json
.venv\Scripts\python.exe -m eval sample --candidates candidates.jsonl --out eval/results/kg_batch.csv
.venv\Scripts\python.exe -m eval stats --annotations eval/results/kg_batch.csv
.venv\Scripts\python.exe -m eval survey --template eval/satisfaction_template.csv
.venv\Scripts\python.exe -m eval survey --responses eval/results/satisfaction.csv --issued 40
```

`run` 逐题记录答错/调用失败，单题失败不中断整批；存在 `errors` 时进程退出码为 1，便于接入 T6.16 的 CI 门禁。结果 JSON 含数据集指纹、抽样分布、端点与耗时，供复现核对。

## 6. 图谱标注

- 候选 JSONL：`kind=node` 需 `node_id / name / chapter / domain`，`kind=relation` 需 `relation_type / relation_source / relation_target / domain`；关系类型限 `CONTAINS / PRECEDES / SIBLING / RELATED`。
- 去重：归一名称（全半角、大小写、标点）与别名（定义首个括号）互查；疑似重复保留进批次并标 `duplicate_of`，不静默删除。
- 抽样：知识点按六域配额（24/24/32/48/40/32，共 200），域内按章节粒度 3:4:3（章/节/知识点）；关系按类型 45/25/10/10（共 90）；候选不足按比例重分配，缺口如实记录。
- 批次列含 `sample_id`、`domain`、`level`；`level` 由章节编号推断（1 章 / 2 节 / 3 知识点）。
- 统计：三人独立判定取多数票，`✓` 计正确，`△/✗/无多数` 不计正确；输出准确率、Wilson 95% 区间与 Fleiss κ；未填齐与非法档位单列，不进入分母。

## 7. 满意度回收（T7.4）

- 回收表列：`response_id / role / stage / course / q1~q7 / feedback_helpful / feedback_improve / feedback_missing / submitted_at`；`role` 接受 `教师 / 学生`（兼容 teacher / student）。
- 评分 1~5，空值或 `无法评价 / 不适用` 记为该题“未评价”，不计入该题分母；总体题 `q7` 未评价的问卷记为无效，不进入 M-3 分母，但保留在回收数中。
- 指标：M-3 = `q7 >= 4` 的问卷数 ÷ 有效问卷数；同时输出 Wilson 95% 区间、回收率（需 `--issued`）、有效率、分题均值与 4 分及以上占比、教师 / 学生分组结果、开放反馈原文。
- 有效样本少于 30 份标为小样本，只作定性结论；取得实测前不宣称 M-3 达标。回收与整改流程见 `docs/T7.4内测与反馈台账.md`。

## 8. 自检

```powershell
.venv\Scripts\python.exe -m eval check
.venv\Scripts\python.exe -m pytest tests/test_eval_dataset.py tests/test_eval_runner.py tests/test_eval_annotation.py tests/test_eval_scorer.py tests/test_eval_survey.py -q
```

`check` 应输出 21 题且无质量提示；单测覆盖数据集校验、知识/拒答分流、汇总、去重、分层抽样、多数票、κ、置信区间与满意度换算。
