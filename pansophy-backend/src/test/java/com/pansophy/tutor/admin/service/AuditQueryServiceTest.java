package com.pansophy.tutor.admin.service;

import com.baomidou.mybatisplus.core.MybatisConfiguration;
import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.core.metadata.TableInfoHelper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.pansophy.tutor.admin.dto.AiUsageAggregate;
import com.pansophy.tutor.admin.dto.AiUsagePage;
import com.pansophy.tutor.admin.dto.AiUsageSummary;
import com.pansophy.tutor.admin.dto.AuditSummary;
import com.pansophy.tutor.admin.dto.ConfigView;
import com.pansophy.tutor.admin.dto.LoginLogView;
import com.pansophy.tutor.admin.dto.OperationLogView;
import com.pansophy.tutor.admin.entity.AiCallLog;
import com.pansophy.tutor.admin.entity.OperationLog;
import com.pansophy.tutor.admin.entity.SystemConfig;
import com.pansophy.tutor.admin.mapper.AiCallLogMapper;
import com.pansophy.tutor.admin.mapper.OperationLogMapper;
import com.pansophy.tutor.admin.mapper.SystemConfigMapper;
import com.pansophy.tutor.auth.entity.LoginLog;
import com.pansophy.tutor.auth.mapper.LoginLogMapper;
import com.pansophy.tutor.common.web.PageResult;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.mapper.CourseMapper;
import com.pansophy.tutor.engine.EngineClient;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.apache.ibatis.builder.MapperBuilderAssistant;
import org.mockito.ArgumentCaptor;
import org.springframework.data.redis.core.StringRedisTemplate;

import javax.sql.DataSource;
import java.time.LocalDateTime;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class AuditQueryServiceTest {

    private static final LocalDateTime FROM = LocalDateTime.of(2026, 11, 26, 0, 0);
    private static final LocalDateTime TO = LocalDateTime.of(2026, 11, 27, 23, 59);

    private OperationLogMapper operationLogMapper;
    private LoginLogMapper loginLogMapper;
    private AiCallLogMapper aiCallLogMapper;
    private SystemConfigMapper systemConfigMapper;
    private CourseMapper courseMapper;
    private AuditQueryService service;

    @BeforeEach
    void setUp() {
        registerTableInfo(OperationLog.class);
        registerTableInfo(LoginLog.class);
        registerTableInfo(SystemConfig.class);
        operationLogMapper = mock(OperationLogMapper.class);
        loginLogMapper = mock(LoginLogMapper.class);
        aiCallLogMapper = mock(AiCallLogMapper.class);
        systemConfigMapper = mock(SystemConfigMapper.class);
        courseMapper = mock(CourseMapper.class);
        service = new AuditQueryService(
                operationLogMapper, loginLogMapper, aiCallLogMapper,
                systemConfigMapper, courseMapper, mock(DataSource.class),
                mock(StringRedisTemplate.class), mock(EngineClient.class));
    }

    /** 桩件环境不加载 Mapper，需显式注册实体元信息，Lambda 列名解析与参数绑定才可用。 */
    private static void registerTableInfo(Class<?> entityType) {
        if (TableInfoHelper.getTableInfo(entityType) != null) {
            return;
        }
        TableInfoHelper.initTableInfo(new MapperBuilderAssistant(new MybatisConfiguration(), ""), entityType);
    }

    private AiCallLog log(Integer success, Integer prompt, Integer completion) {
        AiCallLog entry = new AiCallLog();
        entry.setSuccess(success);
        entry.setPromptTokens(prompt);
        entry.setCompletionTokens(completion);
        return entry;
    }

    @Test
    void configsMapPublicValuesAndMaskSensitiveOrPrivateOnes() {
        SystemConfig publicItem = config("app.model.provider", "deepseek", "model", 1);
        SystemConfig secret = config("app.jwt.secret", "plain-secret", "security", 1);
        SystemConfig privateItem = config("app.feature.beta", "on", "feature", 0);
        when(systemConfigMapper.selectList(any())).thenReturn(List.of(publicItem, secret, privateItem));

        List<ConfigView> views = service.configs();

        assertEquals(3, views.size());
        assertEquals("deepseek", views.get(0).value());
        assertNull(views.get(1).value(), "敏感键值不得回显");
        assertNull(views.get(2).value(), "非公开配置不回显值");
    }

    @Test
    void configsEmptyDatasetYieldsEmptyList() {
        when(systemConfigMapper.selectList(any())).thenReturn(List.of());

        assertTrue(service.configs().isEmpty());
    }

    private SystemConfig config(String key, String value, String group, int isPublic) {
        SystemConfig entry = new SystemConfig();
        entry.setConfigKey(key);
        entry.setConfigValue(value);
        entry.setConfigGroup(group);
        entry.setConfigType("string");
        entry.setDescription(key);
        entry.setIsPublic(isPublic);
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

    @Test
    void summaryReportsTotalsSuccessRateTodayAndLastSevenDays() {
        when(operationLogMapper.selectCount(any())).thenReturn(10L, 6L, 4L, 9L);
        when(loginLogMapper.selectCount(any())).thenReturn(5L, 4L, 2L, 3L);
        when(aiCallLogMapper.selectCount(any())).thenReturn(8L, 6L, 1L, 7L);

        AuditSummary summary = service.summary();

        assertEquals(10, summary.operations().total());
        assertEquals(6, summary.operations().success());
        assertEquals(4, summary.operations().failed());
        assertEquals(60.0, summary.operations().successRate());
        assertEquals(4, summary.operations().today());
        assertEquals(9, summary.operations().last7Days());
        assertEquals(80.0, summary.logins().successRate());
        assertEquals(75.0, summary.aiCalls().successRate());
    }

    @Test
    void aiUsageAggregateGroupsByCourseSceneAndDateWithNames() {
        AiCallLog first = log(1, 10, 5);
        first.setCourseId(1L);
        first.setScene("QA_ASK");
        first.setCreatedAt(LocalDateTime.of(2026, 11, 26, 10, 0));
        AiCallLog second = log(0, null, null);
        second.setCourseId(1L);
        second.setScene("QA_CONTINUE");
        second.setCreatedAt(LocalDateTime.of(2026, 11, 27, 9, 0));
        AiCallLog third = log(1, 3, 1);
        third.setScene("QA_ASK");
        third.setCreatedAt(LocalDateTime.of(2026, 11, 27, 10, 0));
        Course course = new Course();
        course.setId(1L);
        course.setName("计算机网络");

        when(aiCallLogMapper.selectList(any())).thenReturn(List.of(first, second, third));
        when(courseMapper.selectList(any())).thenReturn(List.of(course));

        AiUsageAggregate aggregate = service.aiUsageAggregate(null, null, null, null);

        assertEquals(2, aggregate.byCourse().size());
        assertEquals("1", aggregate.byCourse().get(0).key());
        assertEquals("计算机网络", aggregate.byCourse().get(0).label());
        assertEquals(2, aggregate.byCourse().get(0).calls());
        assertEquals("general", aggregate.byCourse().get(1).key());
        assertEquals("通识问答", aggregate.byCourse().get(1).label());
        assertEquals("QA_ASK", aggregate.byScene().get(0).key());
        assertEquals(2, aggregate.byScene().get(0).calls());
        assertEquals(2, aggregate.daily().size());
        assertEquals(1, aggregate.daily().get(0).calls());
        assertEquals(2, aggregate.daily().get(1).calls());
    }

    @Test
    void aiUsageAggregateEmptyDatasetReturnsNoRows() {
        when(aiCallLogMapper.selectList(any())).thenReturn(List.of());

        AiUsageAggregate aggregate = service.aiUsageAggregate(null, null, null, null);

        assertTrue(aggregate.byCourse().isEmpty());
        assertTrue(aggregate.byScene().isEmpty());
        assertTrue(aggregate.daily().isEmpty());
    }

    private OperationLog operationLog(long id, String action, String status) {
        OperationLog entry = new OperationLog();
        entry.setId(id);
        entry.setUserId(7L);
        entry.setUsername("teacher");
        entry.setModule("KB");
        entry.setAction(action);
        entry.setStatus(status);
        entry.setIp("127.0.0.1");
        entry.setDurationMs(12L);
        entry.setCreatedAt(FROM);
        return entry;
    }

    private LoginLog loginLog(long id, String username, String status) {
        LoginLog entry = new LoginLog();
        entry.setId(id);
        entry.setUserId(7L);
        entry.setUsername(username);
        entry.setLoginStatus(status);
        entry.setIpAddress("127.0.0.1");
        entry.setFailureReason("密码错误");
        entry.setCreatedAt(TO);
        return entry;
    }

    @Test
    @SuppressWarnings("unchecked")
    void operationLogsMapsRecordsAndKeepsPageMetadata() {
        Page<OperationLog> page = new Page<>(2, 10);
        page.setRecords(List.of(operationLog(1L, "CREATE", "SUCCESS"), operationLog(2L, "DELETE", "FAILED")));
        page.setTotal(42L);
        when(operationLogMapper.selectPage(any(), any())).thenReturn(page);

        PageResult<OperationLogView> result = service.operationLogs(7L, "CREATE", "SUCCESS", FROM, TO, 2, 10);

        assertEquals(2, result.records().size());
        assertEquals("CREATE", result.records().get(0).action());
        assertEquals("FAILED", result.records().get(1).status());
        assertEquals(42L, result.total());
        assertEquals(2, result.page());
        assertEquals(10, result.size());

        ArgumentCaptor<Page<OperationLog>> requested = ArgumentCaptor.forClass(Page.class);
        verify(operationLogMapper).selectPage(requested.capture(), any());
        assertEquals(2L, requested.getValue().getCurrent());
        assertEquals(10L, requested.getValue().getSize());
    }

    @Test
    @SuppressWarnings("unchecked")
    void operationLogsBindAllFiltersWhenPresent() {
        when(operationLogMapper.selectPage(any(), any())).thenReturn(new Page<OperationLog>());
        ArgumentCaptor<LambdaQueryWrapper<OperationLog>> wrapper = ArgumentCaptor.forClass(LambdaQueryWrapper.class);

        service.operationLogs(7L, "CREATE", "SUCCESS", FROM, TO, 1, 20);

        verify(operationLogMapper).selectPage(any(), wrapper.capture());
        String sql = wrapper.getValue().getTargetSql();
        var params = wrapper.getValue().getParamNameValuePairs();
        assertTrue(sql.contains("user_id") && sql.contains("action") && sql.contains("status"));
        assertTrue(params.containsValue(7L));
        assertTrue(params.containsValue("CREATE"));
        assertTrue(params.containsValue("SUCCESS"));
        assertTrue(params.containsValue(FROM));
        assertTrue(params.containsValue(TO));
    }

    @Test
    @SuppressWarnings("unchecked")
    void operationLogsSkipBlankActionAndStatusButKeepOtherFilters() {
        when(operationLogMapper.selectPage(any(), any())).thenReturn(new Page<OperationLog>());
        ArgumentCaptor<LambdaQueryWrapper<OperationLog>> wrapper = ArgumentCaptor.forClass(LambdaQueryWrapper.class);

        service.operationLogs(7L, "  ", "", FROM, TO, 1, 20);

        verify(operationLogMapper).selectPage(any(), wrapper.capture());
        String sql = wrapper.getValue().getTargetSql();
        var params = wrapper.getValue().getParamNameValuePairs();
        assertTrue(sql.contains("user_id") && sql.contains("created_at"));
        assertFalse(sql.contains("action"));
        assertFalse(sql.contains("status"));
        assertTrue(params.containsValue(7L));
        assertTrue(params.containsValue(FROM));
        assertTrue(params.containsValue(TO));
        assertFalse(params.containsValue(""));
        assertFalse(params.containsValue("  "));
    }

    @Test
    @SuppressWarnings("unchecked")
    void loginLogsMapsRecordsAndKeepsPageMetadata() {
        Page<LoginLog> page = new Page<>(1, 5);
        page.setRecords(List.of(loginLog(11L, "admin", "FAILURE")));
        page.setTotal(1L);
        when(loginLogMapper.selectPage(any(), any())).thenReturn(page);
        ArgumentCaptor<LambdaQueryWrapper<LoginLog>> wrapper = ArgumentCaptor.forClass(LambdaQueryWrapper.class);

        PageResult<LoginLogView> result = service.loginLogs("admin", "FAILURE", FROM, TO, 1, 5);

        assertEquals(1, result.records().size());
        assertEquals("admin", result.records().get(0).username());
        assertEquals("密码错误", result.records().get(0).failureReason());
        assertEquals(1L, result.total());
        assertEquals(5, result.size());

        verify(loginLogMapper).selectPage(any(), wrapper.capture());
        String sql = wrapper.getValue().getTargetSql();
        var params = wrapper.getValue().getParamNameValuePairs();
        assertTrue(sql.contains("username") && sql.contains("login_status"));
        assertTrue(params.containsValue("admin"));
        assertTrue(params.containsValue("FAILURE"));
        assertTrue(params.containsValue(FROM));
        assertTrue(params.containsValue(TO));
        assertTrue(params.containsValue(FROM));
        assertTrue(params.containsValue(TO));
    }

    @Test
    @SuppressWarnings("unchecked")
    void loginLogsSkipBlankFiltersAndEmptyPage() {
        when(loginLogMapper.selectPage(any(), any())).thenReturn(new Page<LoginLog>());
        ArgumentCaptor<LambdaQueryWrapper<LoginLog>> wrapper = ArgumentCaptor.forClass(LambdaQueryWrapper.class);

        PageResult<LoginLogView> result = service.loginLogs(" ", "", null, null, 1, 10);

        assertEquals(0, result.records().size());
        assertEquals(0L, result.total());
        verify(loginLogMapper).selectPage(any(), wrapper.capture());
        String sql = wrapper.getValue().getTargetSql();
        assertFalse(sql.contains("username"));
        assertFalse(sql.contains("login_status"));
        assertTrue(sql.contains("created_at"));
        assertTrue(wrapper.getValue().getParamNameValuePairs().isEmpty());
    }
}
