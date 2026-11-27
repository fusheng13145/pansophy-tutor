"""图谱标注测试：去重、域×粒度分层抽样、批次表结构、多数票与一致性统计。"""
import csv

import pytest

from eval.annotation import (
    DOMAIN_QUOTAS,
    HEADER,
    annotation_stats,
    build_batch,
    extract_aliases,
    fleiss_kappa,
    infer_level,
    load_candidates,
    majority,
    mark_duplicates,
    normalize_name,
    read_annotations,
    stratified_sample,
    wilson_interval,
    write_batch,
)


def node(node_id: str, name: str, domain: str, chapter: str = "5.3.1", definition: str = "") -> dict:
    return {"kind": "node", "node_id": node_id, "name": name, "domain": domain,
            "definition": definition, "chapter": chapter}


def test_normalize_name_fullwidth_and_punctuation():
    assert normalize_name("ＴＣＰ／IP") == "tcpip"
    assert normalize_name(" 传输层，端口 ") == "传输层端口"
    assert normalize_name(None) == ""


def test_extract_aliases_and_level_inference():
    assert extract_aliases("传输控制协议（TCP）") == {"tcp"}
    aliases = extract_aliases("地址解析协议（ARP、Address Resolution Protocol）")
    assert "arp" in aliases
    assert "addressresolutionprotocol" in aliases
    assert infer_level("第5章") == 1
    assert infer_level("5.3") == 2
    assert infer_level("5.3.1") == 3
    assert infer_level("") == 1


def test_mark_duplicates_by_alias_intersection():
    nodes = [
        node("1", "传输控制协议", "传输层", definition="面向连接的运输层协议（TCP）"),
        node("2", "TCP", "传输层"),
        node("3", "UDP", "传输层"),
    ]
    pool, duplicates = mark_duplicates(nodes)
    assert duplicates == 1
    assert pool[1]["duplicate_of"] == "1"
    assert "duplicate_of" not in pool[2]


def test_shared_generic_alias_does_not_merge_unrelated_names():
    nodes = [
        node("1", "示例甲", "物理层", definition="甲概念（别名）"),
        node("2", "示例乙", "物理层", definition="乙概念（别名）"),
    ]
    pool, duplicates = mark_duplicates(nodes)
    assert duplicates == 0
    assert all("duplicate_of" not in item for item in pool)


def _grid(per_level: int = 20) -> list[dict]:
    chapters = {1: "第{n}章", 2: "{n}.1", 3: "{n}.1.1"}
    candidates = []
    for index, (domain, _) in enumerate(DOMAIN_QUOTAS.items(), 1):
        for level, template in chapters.items():
            for item in range(per_level):
                candidates.append(node(
                    f"{domain}-{level}-{item}",
                    f"{domain}知识点{level}-{item}",
                    domain,
                    chapter=template.format(n=index),
                ))
    return candidates


def test_two_stage_sampling_meets_domain_and_level_quotas():
    candidates = _grid()
    first = stratified_sample(
        candidates, 200, DOMAIN_QUOTAS, seed=20261127,
        key_fn=lambda item: item["domain"],
        inner_key_fn=lambda item: str(infer_level(item["chapter"])),
        inner_weights={"1": 3, "2": 4, "3": 3},
    )
    second = stratified_sample(
        candidates, 200, DOMAIN_QUOTAS, seed=20261127,
        key_fn=lambda item: item["domain"],
        inner_key_fn=lambda item: str(infer_level(item["chapter"])),
        inner_weights={"1": 3, "2": 4, "3": 3},
    )
    assert len(first) == 200
    assert [item["node_id"] for item in first] == [item["node_id"] for item in second]

    domain_counts: dict[str, int] = {domain: 0 for domain in DOMAIN_QUOTAS}
    for item in first:
        domain_counts[item["domain"]] += 1
    assert domain_counts == DOMAIN_QUOTAS

    transport = [item for item in first if item["domain"] == "传输层"]
    level_counts = {1: 0, 2: 0, 3: 0}
    for item in transport:
        level_counts[infer_level(item["chapter"])] += 1
    assert abs(level_counts[1] - level_counts[3]) <= 2
    assert level_counts[2] >= level_counts[1]


def test_shortage_is_redistributed_to_domains_with_surplus():
    candidates = [node(f"a{i}", f"甲{i}", "物理层") for i in range(2)]
    candidates += [node(f"b{i}", f"乙{i}", "网络层") for i in range(20)]
    selected = stratified_sample(
        candidates, 10, {"物理层": 5, "网络层": 5}, seed=1,
        key_fn=lambda item: item["domain"],
    )
    assert len(selected) == 10
    assert sum(1 for item in selected if item["domain"] == "物理层") == 2
    assert sum(1 for item in selected if item["domain"] == "网络层") == 8


def test_build_batch_is_unique_and_header_matches_template(tmp_path):
    candidates = [
        node("1", "TCP", "传输层", definition="传输控制协议（TCP）"),
        node("2", "传输控制协议", "传输层", definition="面向连接协议（TCP）"),
        {"kind": "relation", "relation_type": "CONTAINS", "relation_source": "传输层",
         "relation_target": "TCP", "domain": "传输层", "evidence_note": "§5.3"},
    ]
    rows, summary = build_batch(candidates, node_total=2, relation_total=1)
    assert summary["duplicates"] == 1
    assert summary["sampled_nodes"] == 2
    assert len({row["sample_id"] for row in rows}) == len(rows)
    assert {row["sample_id"][:5] for row in rows} == {"KG-N-", "KG-R-"}
    assert any("疑似重复" in row["disagreement"] for row in rows)
    assert list(rows[0].keys()) == HEADER

    path = write_batch(rows, tmp_path / "batch.csv")
    with open(path, encoding="utf-8") as fh:
        assert next(csv.reader(fh)) == HEADER
    back = read_annotations(path)
    assert back[0]["sample_id"] == "KG-N-001"
    assert back[0]["level"] in ("1", "2", "3")
    assert back[0]["annotator_a"] == ""


def test_load_candidates_rejects_bad_relation_type(tmp_path):
    path = tmp_path / "c.jsonl"
    path.write_text('{"kind":"relation","relation_type":"WRONG","relation_source":"a",'
                    '"relation_target":"b","domain":"网络层"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="relation_type"):
        load_candidates(path)


def test_majority_and_kappa():
    assert majority(["✓", "✓", "✗"])[0] == "✓"
    assert majority(["✓", "△", "✗"])[0] is None
    assert fleiss_kappa([["✓", "✓", "✓"], ["✗", "✗", "✗"]]) == 1.0
    assert fleiss_kappa([["✓", "△", "✗"], ["✓", "△", "✗"]]) == -0.5
    assert fleiss_kappa([]) is None


def test_annotation_stats_accuracy_kappa_and_incomplete():
    base = {key: "" for key in HEADER}
    rows = [
        {**base, "sample_id": "KG-N-001", "domain": "传输层", "annotator_a": "✓",
         "annotator_b": "✓", "annotator_c": "✗"},
        {**base, "sample_id": "KG-N-002", "domain": "传输层", "annotator_a": "✓",
         "annotator_b": "△", "annotator_c": "✗"},
        {**base, "sample_id": "KG-N-003", "domain": "网络层", "annotator_a": "✓",
         "annotator_b": "✓", "annotator_c": "✓"},
        {**base, "sample_id": "KG-N-004", "domain": "网络层", "annotator_a": "△",
         "annotator_b": "△", "annotator_c": "✓"},
        {**base, "sample_id": "KG-N-005", "domain": "网络层", "annotator_a": "✓"},
        {**base, "sample_id": "KG-R-001", "domain": "网络层", "annotator_a": "✓",
         "annotator_b": "✓", "annotator_c": "✓"},
    ]
    stats = annotation_stats(rows)
    assert stats["node"]["total"] == 4
    assert stats["node"]["correct"] == 2
    assert stats["node"]["accuracy"] == 0.5
    assert stats["node"]["no_majority"] == ["KG-N-002"]
    assert stats["node"]["wrong"] == ["KG-N-004"]
    assert -0.1 < stats["node"]["kappa"] < 0.5
    assert stats["relation"]["accuracy"] == 1.0
    assert stats["relation"]["kappa"] == 1.0
    assert stats["incomplete"] == ["KG-N-005"]
    assert 0 <= stats["node"]["ci95"][0] <= 0.5 <= stats["node"]["ci95"][1] <= 1


def test_annotation_stats_flags_invalid_label():
    base = {key: "" for key in HEADER}
    rows = [{**base, "sample_id": "KG-N-001", "annotator_a": "A",
             "annotator_b": "✓", "annotator_c": "✓"}]
    stats = annotation_stats(rows)
    assert stats["invalid_labels"] == ["KG-N-001"]
    assert stats["node"]["total"] == 0


def test_blank_batch_is_all_incomplete():
    rows, _ = build_batch([node("1", "HTTP", "应用层")], node_total=1, relation_total=0)
    stats = annotation_stats(rows)
    assert stats["complete"] == 0
    assert stats["incomplete"] == ["KG-N-001"]


def test_wilson_interval_bounds_and_edges():
    low, high = wilson_interval(17, 20)
    assert 0.6 < low < 0.85 < high < 0.99
    assert wilson_interval(0, 0) == (None, None)
    assert wilson_interval(1, 1)[1] == 1.0
