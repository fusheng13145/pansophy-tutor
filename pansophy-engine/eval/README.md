# 评测工具与数据集（T7.2 / T7.3）

本目录承载检索问答评测集、规则化判分器与图谱标注模板；不进入运行时 `app` 链路，判分逻辑为纯函数，不触达真实模型、图谱或索引。口径以《评测方案与数据集规划.md》为准。

## 目录内容

| 文件 | 用途 |
| --- | --- |
| `qa_dataset.jsonl` | 问答评测集种子（每行一题，JSONL） |
| `scorer.py` | 规则化判分纯函数：要点覆盖、召回、拒答信号、溯源覆盖 |
| `kg_annotation_template.csv` | 图谱知识点 / 关系人工标注空表 |
| `kg_annotation_guide.md` | T7.3 标注说明：分层抽样配额、三人独立判定、分歧仲裁与回流口径 |

## 问答评测集字段（`qa_dataset.jsonl`）

| 字段 | 含义 |
| --- | --- |
| `id` | 题目编号（课程前缀 + 序号，如 `CN-001`） |
| `course` | 归属课程（首版固定「计算机网络」） |
| `domain` | 知识域（体系结构 / 物理层 / 数据链路层 / 网络层 / 传输层 / 应用层） |
| `difficulty` | 难度：`easy / medium / hard` |
| `question` | 自然语言提问 |
| `reference_answer` | 参考答案要点（判定基准；`pending` 题暂为空） |
| `keywords` | 客观判分关键词 / 要点（供覆盖率与召回计算） |
| `reference_status` | `verified`：要点已对照教材正文逐条复核；`pending`：待复核，答案不得作为判分基准 |
| `evidence_section` | 依据所在章节 / 小节 / 图表与页码；无依据时为空 |
| `note` | 复核说明、依据出处与缺口 |

> 定稿口径（T7.2，2026-11-27）：10 题全部为 `verified`，依据为《计算机网络》第八版（谢希仁）正文，`evidence_section` 标注小节与页码。教材 docx 目前取自蓝本原型，正本授权到位后需按同节复核并替换，不改变题目与要点结构。

> 每条参考答案须满足“关键词在参考答案中的自检覆盖率为 1.0”，避免要点写不全而虚抬 `coverage`；自检命令见本文末。指标目标值（M-1~M-5）为结题待验证值，取得实测前不宣称达标。

## 判分指标（`scorer.py`）

| 函数 / 字段 | 口径 |
| --- | --- |
| `coverage` | 答案命中要点关键词数 / 要点总数（答案要点完整度，客观近似分） |
| `recall_at_k` | 关键词在 Top-k 召回片段中的覆盖率（检索召回信号，不计入答案正确率） |
| `refused` | 是否诚实声明知识库未涵盖（低幻觉信号；拒答不等于答案正确） |
| `traceable` | 溯源列表非空且每条含来源标识（`doc` / `source`） |

关键词按归一化（小写、去标点空白）后的子串包含匹配；判定以答案与课程依据的一致性为准，规则化命中不等同于答案正确，语义级判定（可选 LLM-as-judge）在评测执行阶段补充。

## 图谱标注表（`kg_annotation_template.csv`）

| 列 | 含义 |
| --- | --- |
| `sample_id` / `domain` | 样本编号（`KG-N-001` / `KG-R-001`）与所属知识域，供分层统计与复现 |
| `node_id` / `name` / `definition` / `chapter` | 被标注知识点标识、名称、定义（截断）、所属章节 |
| `annotator_a/b/c` | 三名标注者独立档位：`✓` 正确 / `△` 部分 / `✗` 错误 |
| `relation_type` | 受控关系类型：`CONTAINS / PRECEDES / SIBLING / RELATED` |
| `relation_source` / `relation_target` | 关系两端知识点名称 |
| `evidence_note` | 判定依据 |
| `disagreement` | 分歧说明与异议理由 |

抽样先过自动重复检测（归一名称 / 别名相交），覆盖各知识域；标注结果回流 T2.4 校验闭环：`✗` 删除或重做，`△` 修正后复核。首轮三人独立标注待图谱抽取链路可用后组织；抽样方案与操作口径见 `kg_annotation_guide.md`。

## 执行衔接

- T7.2：参考答案与要点已定稿（10 题 / `verified`，判分器就绪）；生成链路可用后逐题调用问答服务，用 `scorer` 汇总覆盖 / 召回 / 拒答 / 溯源对照记录。
- T7.3：抽取候选入库后，按 `kg_annotation_guide.md` 的分层配额抽样并组织三人独立标注，统计实体 / 关系一致率并形成问题图谱清单。
- 当前局限：云端对话模型额度不足、本地推理模型抽取不稳，图谱候选与生成答案的实测记录待模型通道恢复后补齐。

## 自检命令

```powershell
Set-Location pansophy-engine
.venv\Scripts\python.exe -c "import json,sys; sys.path.insert(0,'.'); from eval.scorer import coverage; rows=[json.loads(l) for l in open('eval/qa_dataset.jsonl',encoding='utf-8') if l.strip()]; print(min(coverage(r['reference_answer'],r['keywords']) for r in rows), len(rows))"
```

期望输出 `1.0 10`：每题关键词自检覆盖率均为 100%。
