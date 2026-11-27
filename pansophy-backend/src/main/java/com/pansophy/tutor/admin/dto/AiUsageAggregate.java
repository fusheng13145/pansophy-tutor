package com.pansophy.tutor.admin.dto;

import java.util.List;

/** AI 用量聚合视图：按课程、场景拆分与按日趋势。 */
public record AiUsageAggregate(
        List<AiUsageBucket> byCourse,
        List<AiUsageBucket> byScene,
        List<AiUsageDaily> daily
) {
}
