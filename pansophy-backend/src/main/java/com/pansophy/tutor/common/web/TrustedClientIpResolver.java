package com.pansophy.tutor.common.web;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;

/**
 * 安全决策用的客户端 IP 单点解析器（T6.18）。
 *
 * <p><b>为什么必须单点</b>：限流键、登录失败节流键、审计 IP 若各自解析，同一安全语义就会有两份实现。
 * 直连或客户端可触达应用的形态下，{@code X-Forwarded-For} 最左段完全由客户端控制——逐请求换头即可
 * 造出"全新键"，限流与失败计数永远到不了阈值，等于没有防护。</p>
 *
 * <p><b>取值策略</b>：{@code app.security.trust-proxy-header=false}（默认，直连/本地开发）一律以
 * {@code request.getRemoteAddr()} 为准；置为 {@code true}（生产，位于可信反代之后）才取反代<b>覆写</b>语义
 * 设置的 {@code X-Real-IP}，缺失 / 空白 / {@code unknown} / 超长（>45，超 IPv6 文本上限）时回退 TCP 对端地址。</p>
 *
 * <p><b>警示</b>：无受信反代时开启该开关，等于把 IP 维度交还攻击者，缺陷原样复活。</p>
 */
@Component
public class TrustedClientIpResolver {

    /** IPv6 文本表示上限长度（含分组冒号），超长视为异常输入直接回退。 */
    private static final int MAX_IP_LENGTH = 45;

    private final boolean trustProxyHeader;

    public TrustedClientIpResolver(
            @Value("${app.security.trust-proxy-header:false}") boolean trustProxyHeader) {
        this.trustProxyHeader = trustProxyHeader;
    }

    /**
     * 解析用于安全决策的客户端 IP。
     *
     * @param request 当前 HTTP 请求
     * @return 可信客户端 IP；无法确定时返回 TCP 对端地址（不返回 null）
     */
    public String resolve(HttpServletRequest request) {
        if (trustProxyHeader) {
            String realIp = request.getHeader("X-Real-IP");
            if (isUsable(realIp)) {
                return realIp.trim();
            }
        }
        return request.getRemoteAddr();
    }

    /** 反代头值是否可用：非空、非空白、非 {@code unknown}、长度不超过 IPv6 上限。 */
    private boolean isUsable(String value) {
        if (!StringUtils.hasText(value)) {
            return false;
        }
        String trimmed = value.trim();
        if (trimmed.equalsIgnoreCase("unknown")) {
            return false;
        }
        return trimmed.length() <= MAX_IP_LENGTH;
    }
}
