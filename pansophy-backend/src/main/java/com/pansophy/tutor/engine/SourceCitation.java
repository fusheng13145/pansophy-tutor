package com.pansophy.tutor.engine;

/**
 * 溯源条目：回答结论对应的课程资料出处，与引擎侧 SourceCitation 契约一一对应。
 *
 * @param doc      文档名 / 标识
 * @param section  章节定位
 * @param chunk    文本块定位
 * @param evidence 命中的原文片段
 */
public record SourceCitation(String doc, String section, String chunk, String evidence) {
}
