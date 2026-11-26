package com.pansophy.tutor.admin.dto;

import com.pansophy.tutor.common.web.PageResult;

/** AI 用量分页 + 汇总响应。 */
public record AiUsagePage(PageResult<AiUsageView> page, AiUsageSummary summary) {
}
