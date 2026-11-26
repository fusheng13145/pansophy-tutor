package com.pansophy.tutor.qa.dto;

/**
 * 一轮历史消息：角色 user / assistant，内容为文本。
 */
public record QaMessage(String role, String content) {
}
