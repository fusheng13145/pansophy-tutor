package com.pansophy.tutor.admin.service;

import com.pansophy.tutor.admin.entity.OperationLog;
import com.pansophy.tutor.admin.mapper.OperationLogMapper;
import com.pansophy.tutor.common.web.TrustedClientIpResolver;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

/**
 * T6.18：审计 IP 与登录节流 / 限流同源，伪造 X-Forwarded-For 不得写进审计。
 */
class OperationLogWriterTest {

    @AfterEach
    void clearContext() {
        RequestContextHolder.resetRequestAttributes();
    }

    @Test
    void auditIpIgnoresForgedForwardedFor() {
        OperationLogMapper mapper = mock(OperationLogMapper.class);
        OperationLogWriter writer = new OperationLogWriter(mapper, new TrustedClientIpResolver(false));

        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/api/v1/kg/nodes");
        request.setRemoteAddr("10.0.0.9");
        request.addHeader("X-Forwarded-For", "1.2.3.4");
        RequestContextHolder.setRequestAttributes(new ServletRequestAttributes(request));

        writer.recordSuccess("KG", "CREATE", "NODE", "传输层", "POST /api/v1/kg/nodes", "{}");

        ArgumentCaptor<OperationLog> captor = ArgumentCaptor.forClass(OperationLog.class);
        verify(mapper).insert(captor.capture());
        assertEquals("10.0.0.9", captor.getValue().getIp());
    }
}
