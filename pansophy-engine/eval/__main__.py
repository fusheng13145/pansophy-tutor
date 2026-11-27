"""评测工具统一入口：`python -m eval <check|run|merge|sample|stats|survey>`。

T7.2、T7.3、T7.4 共用一套数据/指标口径：check 校验问答集，run/merge 走问答评测，
sample/stats 走图谱标注，survey 汇总满意度回收表；均不需要模型即可执行 check / sample / survey。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from eval.annotation import (
    build_batch,
    read_annotations,
    annotation_stats,
    load_candidates,
    write_batch,
)
from eval.dataset import (
    DEFAULT_DATASET,
    audit,
    dataset_digest,
    distribution,
    load_dataset,
    ready_questions,
)
from eval.runner import run, write_json, write_report
from eval.survey import load_responses, summarize, write_report as write_survey_report, write_template


def _check(args: argparse.Namespace) -> int:
    rows = load_dataset(args.dataset)
    ready = ready_questions(rows)
    stats = distribution(rows)
    print(f"题目={stats['total']} 可评测={len(ready)} 关键词={stats['keywords_total']} "
          f"sha256_16={dataset_digest(args.dataset)}")
    print(f"知识域={stats['domains']}")
    print(f"难度={stats['difficulties']} 题型={stats['categories']}")
    for warning in audit(rows):
        print(f"[提示] {warning}")
    for row in rows:
        print(f"  {row['id']} [{row['domain']}/{row['difficulty']}/{row['category']}] "
              f"{len(row['keywords'])} 要点 · {row['evidence_section']}")
    return 0


def _run(args: argparse.Namespace) -> int:
    ids = [item.strip() for item in args.filter.split(",")] if args.filter else None
    document = run(
        dataset_path=args.dataset, base_url=args.base, course_id=args.course_id,
        course_ref=args.course_ref, top_k=args.top_k, timeout=args.timeout,
        ids=ids, tag=args.tag, notes=args.notes,
    )
    out = write_json(document, Path(args.out or f"eval/results/run-{args.tag}.json"))
    summary = document["summary"]
    print(f"题数={summary['total']} 知识={summary['knowledge']} 拒答={summary['refusal']} "
          f"错误={summary['errors']}")
    for key in ("coverage", "recall_at_k", "refused_rate", "refusal_accuracy",
                "traceable_rate", "avg_latency_ms"):
        print(f"  {key}: {summary[key]}")
    print(f"结果已写入 {out}")
    return 0 if summary["errors"] == 0 else 1


def _merge(args: argparse.Namespace) -> int:
    documents = [json.loads(Path(path).read_text(encoding="utf-8")) for path in args.merge]
    out = write_report(documents, args.out or "eval/results/report.md")
    print(f"对比报告已写入 {out}")
    return 0


def _sample(args: argparse.Namespace) -> int:
    rows, summary = build_batch(
        load_candidates(args.candidates),
        node_total=args.node_total, relation_total=args.relation_total, seed=args.seed,
    )
    out = write_batch(rows, args.out)
    if args.summary:
        Path(args.summary).write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(f"候选节点={summary['candidates_nodes']} 去重后={summary['unique_nodes']} "
          f"疑似重复={summary['duplicates']}")
    print(f"抽样节点={summary['sampled_nodes']}/{args.node_total} "
          f"粒度={summary['node_level_dist']} 域={summary['node_domain_dist']}")
    print(f"抽样关系={summary['sampled_relations']}/{args.relation_total} "
          f"类型={summary['relation_type_dist']} 缺口={summary['node_shortfall']}+{summary['relation_shortfall']}")
    print(f"批次已写入 {out}")
    return 0


def _stats(args: argparse.Namespace) -> int:
    result = annotation_stats(read_annotations(args.annotations))
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    for kind in ("node", "relation"):
        item = result[kind]
        print(f"{kind}: 有效={item['total']} 正确={item['correct']} "
              f"准确率={item['accuracy']} 95%CI={item['ci95']} κ={item['kappa']} "
              f"无多数={len(item['no_majority'])} 非✓={len(item['wrong'])}")
    print(f"未填齐={len(result['incomplete'])} 非法档位={len(result['invalid_labels'])}")
    return 0


def _survey(args: argparse.Namespace) -> int:
    if args.template:
        out = write_template(args.template)
        print(f"回收表模板已写入 {out}")
        return 0
    if not args.responses:
        raise SystemExit("survey 需要 --responses 或 --template")
    result = summarize(load_responses(args.responses), issued=args.issued)
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    report = write_survey_report(result, args.report or "eval/results/satisfaction.md")
    print(f"回收={result['returned']} 有效={result['valid']} 满意度={result['satisfaction']} "
          f"95%CI={result['satisfaction_ci95']} 小样本={'是' if result['small_sample'] else '否'}")
    print(f"汇总报告已写入 {report}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m eval", description="T7.2/T7.3 评测工具")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="校验评测集结构、分布与质量提示")
    check.add_argument("--dataset", default=str(DEFAULT_DATASET))
    check.set_defaults(func=_check)

    run_cmd = sub.add_parser("run", help="调用引擎执行一轮问答评测")
    run_cmd.add_argument("--dataset", default=str(DEFAULT_DATASET))
    run_cmd.add_argument("--base", default="http://127.0.0.1:8001")
    run_cmd.add_argument("--course-id", type=int, default=None)
    run_cmd.add_argument("--course-ref", default=None)
    run_cmd.add_argument("--top-k", type=int, default=5)
    run_cmd.add_argument("--timeout", type=float, default=120.0)
    run_cmd.add_argument("--filter", default=None, help="按题目 id 过滤，逗号分隔")
    run_cmd.add_argument("--tag", default="run")
    run_cmd.add_argument("--notes", default="")
    run_cmd.add_argument("--out", default=None)
    run_cmd.set_defaults(func=_run)

    merge = sub.add_parser("merge", help="合并多轮结果生成 Markdown 报告")
    merge.add_argument("runs", nargs="+")
    merge.add_argument("--out", default="eval/results/report.md")
    merge.set_defaults(func=_merge)

    sample = sub.add_parser("sample", help="按分层配额生成标注批次 CSV")
    sample.add_argument("--candidates", required=True)
    sample.add_argument("--out", required=True)
    sample.add_argument("--node-total", type=int, default=200)
    sample.add_argument("--relation-total", type=int, default=90)
    sample.add_argument("--seed", type=int, default=20261127)
    sample.add_argument("--summary", default=None)
    sample.set_defaults(func=_sample)

    stats = sub.add_parser("stats", help="统计回填后的标注准确率与一致性")
    stats.add_argument("--annotations", required=True)
    stats.add_argument("--out", default=None)
    stats.set_defaults(func=_stats)

    survey = sub.add_parser("survey", help="校验满意度回收表并汇总 M-3")
    survey.add_argument("--responses", default=None)
    survey.add_argument("--template", default=None, help="输出空回收表模板后退出")
    survey.add_argument("--issued", type=int, default=None, help="发放数，用于计算回收率")
    survey.add_argument("--out", default=None, help="汇总 JSON 输出路径")
    survey.add_argument("--report", default="eval/results/satisfaction.md")
    survey.set_defaults(func=_survey)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
