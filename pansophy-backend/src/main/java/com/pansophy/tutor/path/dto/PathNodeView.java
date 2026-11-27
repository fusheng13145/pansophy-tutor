package com.pansophy.tutor.path.dto;

import java.util.List;

/**
 * 路径节点视图：图谱知识点属性 + 个人学习状态（LP-4）。
 *
 * @param nodeRef     图谱节点标准名
 * @param type        节点类型（COURSE / CHAPTER / CONCEPT / SUB_CONCEPT）
 * @param definition  知识点定义
 * @param chapter     归属章节
 * @param aliases     别名列表
 * @param orderIndex  路径顺序（由基础到进阶，从 0 起）
 * @param learnStatus 学习状态：NOT_STARTED / LEARNING / LEARNED
 */
public record PathNodeView(
        String nodeRef,
        String type,
        String definition,
        String chapter,
        List<String> aliases,
        Integer orderIndex,
        String learnStatus
) {
}
