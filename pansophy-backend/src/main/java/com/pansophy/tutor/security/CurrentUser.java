package com.pansophy.tutor.security;

/**
 * 已认证主体：存入 SecurityContext 的认证对象 principal。
 *
 * @param userId   用户主键
 * @param username 登录账号
 * @param role     库内现行角色（每请求实时加载，非令牌快照）
 */
public record CurrentUser(Long userId, String username, String role) {
}
