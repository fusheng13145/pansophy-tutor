package com.pansophy.tutor.admin.service;

import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.pansophy.tutor.admin.dto.AiUsagePage;
import com.pansophy.tutor.admin.dto.AiUsageSummary;
import com.pansophy.tutor.admin.entity.AiCallLog;
import com.pansophy.tutor.admin.mapper.AiCallLogMapper;
import com.pansophy.tutor.admin.mapper.OperationLogMapper;
import com.pansophy.tutor.admin.mapper.SystemConfigMapper;
import com.pansophy.tutor.auth.mapper.LoginLogMapper;
import com.pansophy.tutor.engine.EngineClient;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.data.redis.core.StringRedisTemplate;

import javax.sql.DataSource;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class AuditQueryServiceTest {

    private AiCallLogMapper aiCallLogMapper;
    private AuditQueryService service;

    @BeforeEach
    void setUp() {
        aiCallLogMapper = mock(AiCallLogMapper.class);
        service = new AuditQueryService(
                mock(OperationLogMapper.class), mock(LoginLogMapper.class), aiCallLogMapper,
                mock(SystemConfigMapper.class), mock(DataSource.class),
                mock(StringRedisTemplate.class), mock(EngineClient.class));
    }

    private AiCallLog log(Integer success, Integer prompt, Integer completion) {
        AiCallLog entry = new AiCallLog();
        entry.setSuccess(success);
        entry.setPromptTokens(prompt);
        entry.setCompletionTokens(completion);
        return entry;
    }

    @Test
    void aiUsageAggregatesSuccessFailureAndTokenTotalsWithNullAsZero() {
        List<AiCallLog> logs = List.of(
                log(1, 10, 5),
                log(0, null, null),
                log(1, 20, 15));
        when(aiCallLogMapper.selectPage(any(), any())).thenReturn(new Page<>());
        when(aiCallLogMapper.selectList(any())).thenReturn(logs);

        AiUsagePage page = service.aiUsage(null, null, null, null, null, 1, 20);
        AiUsageSummary summary = page.summary();

        assertEquals(3, summary.totalCalls());
        assertEquals(2, summary.successCalls());
        assertEquals(1, summary.failedCalls());
        assertEquals(30, summary.totalPromptTokens());
        assertEquals(20, summary.totalCompletionTokens());
    }

    @Test
    void aiUsageEmptyDatasetYieldsZeroSummary() {
        when(aiCallLogMapper.selectPage(any(), any())).thenReturn(new Page<>());
        when(aiCallLogMapper.selectList(any())).thenReturn(List.of());

        AiUsageSummary summary = service.aiUsage(null, null, "QA_ASK", null, null, 1, 20).summary();

        assertEquals(0, summary.totalCalls());
        assertEquals(0, summary.successCalls());
        assertEquals(0, summary.failedCalls());
        assertEquals(0, summary.totalPromptTokens());
        assertEquals(0, summary.totalCompletionTokens());
    }
}
