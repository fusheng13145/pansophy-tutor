package com.pansophy.tutor.qa.dto;

import com.fasterxml.jackson.databind.JsonNode;
import com.pansophy.tutor.engine.SourceCitation;

import java.util.List;

/**
 * 问答响应（QA-5 / QA-6 / QA-7）：自然语言答案、链路状态、溯源条目与会话标识。
 *
 * @param sessionId     会话业务 ID（新建或续用的会话）
 * @param answer        模型生成的答案；依据不足时为保守话术
 * @param answerMode    问答模式：hybrid / graph / vector / llm
 * @param mode          链路状态：FULL 完整 / DEGRADED 降级 / UNAVAILABLE 不可用
 * @param provider      对话模型提供方
 * @param model         对话模型标识
 * @param usedLlm       本轮是否实际调用了对话模型（无依据保守回答时为 false）
 * @param graphDegraded 图谱存储是否降级为纯文本检索
 * @param hits          命中的召回片段（可选回传）
 * @param sources       溯源条目（文档 / 章节 / 知识点）
 */
public record QaAskResponse(
        String sessionId,
        String answer,
        String answerMode,
        String mode,
        String provider,
        String model,
        Boolean usedLlm,
        Boolean graphDegraded,
        JsonNode hits,
        List<SourceCitation> sources
) {
}
