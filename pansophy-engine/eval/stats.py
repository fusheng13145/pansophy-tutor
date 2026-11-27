"""评测统计内核：Wilson 区间与 Fleiss κ，供标注与满意度共用。"""
from __future__ import annotations

import math
from collections import Counter
from typing import Sequence

DEFAULT_CATEGORIES = ("✓", "△", "✗")


def fleiss_kappa(label_rows: Sequence[Sequence[str]], categories: Sequence[str] = DEFAULT_CATEGORIES) -> float | None:
    """Fleiss' κ：多名标注者的类别一致性（扣除随机一致后的实际一致度）。"""
    rows = [list(labels) for labels in label_rows if len(labels) == 3]
    total = len(rows)
    if total == 0:
        return None
    p_i = []
    category_totals = Counter()
    for labels in rows:
        counts = Counter(labels)
        for label, count in counts.items():
            category_totals[label] += count
        p_i.append(sum(count * (count - 1) for count in counts.values()) / (3 * 2))
    p_bar = sum(p_i) / total
    p_e = sum((category_totals[label] / (total * 3)) ** 2 for label in categories)
    if p_e >= 1:
        # 全部标注同档时随机一致度为 1，κ 无定义；全票一致按 1.0 报告并注明口径。
        return 1.0 if p_bar >= 1 else None
    return round((p_bar - p_e) / (1 - p_e), 4)


def wilson_interval(success: int, total: int, *, z: float = 1.96) -> tuple[float | None, float | None]:
    """Wilson 95% 置信区间（比例指标，小样本不越界）。"""
    if total <= 0:
        return None, None
    p = success / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4)
