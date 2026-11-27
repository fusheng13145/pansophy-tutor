package com.pansophy.tutor.path.dto;

/**
 * 路径上的前驱依赖边（LP-3）：source(前置) -> target(后继)。
 *
 * @param source 前置知识点标准名
 * @param target 后继知识点标准名
 * @param type   关系类型（PRECEDES）
 */
public record PathEdgeView(String source, String target, String type) {
}
