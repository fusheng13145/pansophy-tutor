package com.pansophy.tutor.auth.entity;

/** 会话状态：有效 / 已吊销（登出或管理员强制下线）。 */
public enum SessionStatus {
    ACTIVE, REVOKED
}
