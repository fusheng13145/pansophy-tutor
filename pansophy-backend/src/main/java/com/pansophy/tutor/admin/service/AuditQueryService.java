package com.pansophy.tutor.admin.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.pansophy.tutor.admin.dto.AiUsageAggregate;
import com.pansophy.tutor.admin.dto.AiUsageBucket;
import com.pansophy.tutor.admin.dto.AiUsageDaily;
import com.pansophy.tutor.admin.dto.AiUsagePage;
import com.pansophy.tutor.admin.dto.AiUsageSummary;
import com.pansophy.tutor.admin.dto.AiUsageView;
import com.pansophy.tutor.admin.dto.AuditKpi;
import com.pansophy.tutor.admin.dto.AuditSummary;
import com.pansophy.tutor.admin.dto.ConfigView;
import com.pansophy.tutor.admin.dto.HealthView;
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
import com.pansophy.tutor.engine.EngineHealth;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;

import javax.sql.DataSource;
import java.sql.Connection;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.stream.Collectors;

/**
 * 管理审计查询（AD-3 / AD-4 / AD-5 / AD-6）：日志与用量只读查询、配置查看、依赖健康探测。
 * 审计日志只追加，本服务不提供任何写入口径。
 */
@Service
public class AuditQueryService {

    private final OperationLogMapper operationLogMapper;
    private final LoginLogMapper loginLogMapper;
    private final AiCallLogMapper aiCallLogMapper;
    private final SystemConfigMapper systemConfigMapper;
    private final CourseMapper courseMapper;
    private final DataSource dataSource;
    private final StringRedisTemplate redisTemplate;
    private final EngineClient engineClient;

    public AuditQueryService(OperationLogMapper operationLogMapper,
                             LoginLogMapper loginLogMapper,
                             AiCallLogMapper aiCallLogMapper,
                             SystemConfigMapper systemConfigMapper,
                             CourseMapper courseMapper,
                             DataSource dataSource,
                             StringRedisTemplate redisTemplate,
                             EngineClient engineClient) {
        this.operationLogMapper = operationLogMapper;
        this.loginLogMapper = loginLogMapper;
        this.aiCallLogMapper = aiCallLogMapper;
        this.systemConfigMapper = systemConfigMapper;
        this.courseMapper = courseMapper;
        this.dataSource = dataSource;
        this.redisTemplate = redisTemplate;
        this.engineClient = engineClient;
    }

    public PageResult<OperationLogView> operationLogs(Long userId, String action, String status,
                                                     LocalDateTime from, LocalDateTime to,
                                                     int pageNum, int size) {
        LambdaQueryWrapper<OperationLog> wrapper = new LambdaQueryWrapper<OperationLog>()
                .eq(userId != null, OperationLog::getUserId, userId)
                .eq(action != null && !action.isBlank(), OperationLog::getAction, action)
                .eq(status != null && !status.isBlank(), OperationLog::getStatus, status)
                .ge(from != null, OperationLog::getCreatedAt, from)
                .le(to != null, OperationLog::getCreatedAt, to)
                .orderByDesc(OperationLog::getCreatedAt);
        Page<OperationLog> page = operationLogMapper.selectPage(new Page<>(pageNum, size), wrapper);
        List<OperationLogView> records = page.getRecords().stream().map(OperationLogView::from).toList();
        return PageResult.of(records, page.getTotal(), pageNum, size);
    }

    public PageResult<LoginLogView> loginLogs(String username, String status,
                                              LocalDateTime from, LocalDateTime to,
                                              int pageNum, int size) {
        LambdaQueryWrapper<LoginLog> wrapper = new LambdaQueryWrapper<LoginLog>()
                .eq(username != null && !username.isBlank(), LoginLog::getUsername, username)
                .eq(status != null && !status.isBlank(), LoginLog::getLoginStatus, status)
                .ge(from != null, LoginLog::getCreatedAt, from)
                .le(to != null, LoginLog::getCreatedAt, to)
                .orderByDesc(LoginLog::getCreatedAt);
        Page<LoginLog> page = loginLogMapper.selectPage(new Page<>(pageNum, size), wrapper);
        List<LoginLogView> records = page.getRecords().stream().map(LoginLogView::from).toList();
        return PageResult.of(records, page.getTotal(), pageNum, size);
    }

    public AiUsagePage aiUsage(Long userId, Long courseId, String scene,
                               LocalDateTime from, LocalDateTime to,
                               int pageNum, int size) {
        LambdaQueryWrapper<AiCallLog> wrapper = aiUsageFilter(userId, courseId, scene, from, to)
                .orderByDesc(AiCallLog::getCreatedAt);

        Page<AiCallLog> page = aiCallLogMapper.selectPage(new Page<>(pageNum, size), wrapper);
        List<AiUsageView> records = page.getRecords().stream().map(AiUsageView::from).toList();

        List<AiCallLog> all = aiCallLogMapper.selectList(wrapper);
        long success = all.stream().filter(log -> Integer.valueOf(1).equals(log.getSuccess())).count();
        long promptTokens = all.stream().mapToLong(log -> log.getPromptTokens() == null ? 0 : log.getPromptTokens()).sum();
        long completionTokens = all.stream().mapToLong(log -> log.getCompletionTokens() == null ? 0 : log.getCompletionTokens()).sum();
        AiUsageSummary summary = new AiUsageSummary(all.size(), success, all.size() - success, promptTokens, completionTokens);

        return new AiUsagePage(PageResult.of(records, page.getTotal(), pageNum, size), summary);
    }

    /** AD-3 / AD-4：操作、登录、AI 调用三组 KPI，口径与明细分页一致。 */
    public AuditSummary summary() {
        LocalDateTime todayStart = LocalDate.now().atStartOfDay();
        LocalDateTime weekStart = todayStart.minusDays(6);

        AuditKpi operations = AuditKpi.of(
                operationLogMapper.selectCount(new LambdaQueryWrapper<>()),
                operationLogMapper.selectCount(new LambdaQueryWrapper<OperationLog>()
                        .eq(OperationLog::getStatus, "SUCCESS")),
                operationLogMapper.selectCount(new LambdaQueryWrapper<OperationLog>()
                        .ge(OperationLog::getCreatedAt, todayStart)),
                operationLogMapper.selectCount(new LambdaQueryWrapper<OperationLog>()
                        .ge(OperationLog::getCreatedAt, weekStart)));

        AuditKpi logins = AuditKpi.of(
                loginLogMapper.selectCount(new LambdaQueryWrapper<>()),
                loginLogMapper.selectCount(new LambdaQueryWrapper<LoginLog>()
                        .eq(LoginLog::getLoginStatus, "SUCCESS")),
                loginLogMapper.selectCount(new LambdaQueryWrapper<LoginLog>()
                        .ge(LoginLog::getCreatedAt, todayStart)),
                loginLogMapper.selectCount(new LambdaQueryWrapper<LoginLog>()
                        .ge(LoginLog::getCreatedAt, weekStart)));

        AuditKpi aiCalls = AuditKpi.of(
                aiCallLogMapper.selectCount(new LambdaQueryWrapper<>()),
                aiCallLogMapper.selectCount(new LambdaQueryWrapper<AiCallLog>()
                        .eq(AiCallLog::getSuccess, 1)),
                aiCallLogMapper.selectCount(new LambdaQueryWrapper<AiCallLog>()
                        .ge(AiCallLog::getCreatedAt, todayStart)),
                aiCallLogMapper.selectCount(new LambdaQueryWrapper<AiCallLog>()
                        .ge(AiCallLog::getCreatedAt, weekStart)));

        return new AuditSummary(operations, logins, aiCalls);
    }

    /** AD-5：AI 用量按课程 / 场景聚合与按日趋势；无调用不产生分组行。 */
    public AiUsageAggregate aiUsageAggregate(Long courseId, String scene,
                                             LocalDateTime from, LocalDateTime to) {
        List<AiCallLog> logs = aiCallLogMapper.selectList(
                aiUsageFilter(null, courseId, scene, from, to));
        if (logs.isEmpty()) {
            return new AiUsageAggregate(List.of(), List.of(), List.of());
        }

        Map<Long, UsageTotals> byCourse = new HashMap<>();
        Map<String, UsageTotals> byScene = new HashMap<>();
        Map<LocalDate, UsageTotals> daily = new HashMap<>();
        for (AiCallLog log : logs) {
            byCourse.computeIfAbsent(log.getCourseId(), key -> new UsageTotals()).add(log);
            byScene.computeIfAbsent(log.getScene() == null ? "UNKNOWN" : log.getScene(),
                    key -> new UsageTotals()).add(log);
            if (log.getCreatedAt() != null) {
                daily.computeIfAbsent(log.getCreatedAt().toLocalDate(), key -> new UsageTotals()).add(log);
            }
        }

        Map<Long, String> courseNames = courseMapper.selectList(new LambdaQueryWrapper<>())
                .stream()
                .collect(Collectors.toMap(Course::getId, Course::getName, (left, right) -> left));

        List<Map.Entry<Long, UsageTotals>> courseRows = new ArrayList<>(byCourse.entrySet());
        courseRows.sort((left, right) -> {
            int byCalls = Long.compare(right.getValue().calls, left.getValue().calls);
            if (byCalls != 0) {
                return byCalls;
            }
            long leftKey = left.getKey() == null ? Long.MAX_VALUE : left.getKey();
            long rightKey = right.getKey() == null ? Long.MAX_VALUE : right.getKey();
            return Long.compare(leftKey, rightKey);
        });
        List<AiUsageBucket> courses = courseRows.stream()
                .map(row -> row.getValue().bucket(
                        row.getKey() == null ? "general" : String.valueOf(row.getKey()),
                        row.getKey() == null ? "通识问答"
                                : courseNames.getOrDefault(row.getKey(), "课程 #" + row.getKey())))
                .toList();

        List<Map.Entry<String, UsageTotals>> sceneRows = new ArrayList<>(byScene.entrySet());
        sceneRows.sort((left, right) -> {
            int byCalls = Long.compare(right.getValue().calls, left.getValue().calls);
            return byCalls != 0 ? byCalls : left.getKey().compareTo(right.getKey());
        });
        List<AiUsageBucket> scenes = sceneRows.stream()
                .map(row -> row.getValue().bucket(row.getKey(), row.getKey()))
                .toList();

        List<AiUsageDaily> trend = daily.entrySet().stream()
                .sorted(Map.Entry.comparingByKey())
                .map(row -> row.getValue().daily(row.getKey()))
                .toList();

        return new AiUsageAggregate(courses, scenes, trend);
    }

    private LambdaQueryWrapper<AiCallLog> aiUsageFilter(Long userId, Long courseId, String scene,
                                                        LocalDateTime from, LocalDateTime to) {
        return new LambdaQueryWrapper<AiCallLog>()
                .eq(userId != null, AiCallLog::getUserId, userId)
                .eq(courseId != null, AiCallLog::getCourseId, courseId)
                .eq(scene != null && !scene.isBlank(), AiCallLog::getScene, scene)
                .ge(from != null, AiCallLog::getCreatedAt, from)
                .le(to != null, AiCallLog::getCreatedAt, to);
    }

    private static final class UsageTotals {
        private long calls;
        private long success;
        private long promptTokens;
        private long completionTokens;

        private void add(AiCallLog log) {
            calls++;
            if (Integer.valueOf(1).equals(log.getSuccess())) {
                success++;
            }
            promptTokens += log.getPromptTokens() == null ? 0 : log.getPromptTokens();
            completionTokens += log.getCompletionTokens() == null ? 0 : log.getCompletionTokens();
        }

        private AiUsageBucket bucket(String key, String label) {
            return new AiUsageBucket(key, label, calls, success, calls - success,
                    promptTokens, completionTokens);
        }

        private AiUsageDaily daily(LocalDate date) {
            return new AiUsageDaily(date, calls, success, calls - success,
                    promptTokens, completionTokens);
        }
    }

    public List<ConfigView> configs() {
        return systemConfigMapper.selectList(new LambdaQueryWrapper<SystemConfig>()
                        .orderByAsc(SystemConfig::getConfigGroup, SystemConfig::getSortOrder, SystemConfig::getConfigKey))
                .stream()
                .map(ConfigView::from)
                .toList();
    }

    public HealthView health() {
        List<HealthView.Dependency> dependencies = new ArrayList<>();
        dependencies.add(probeMysql());
        dependencies.add(probeRedis());
        dependencies.add(new HealthView.Dependency("neo4j", "UNKNOWN", "图谱存储探测未接入"));
        dependencies.add(new HealthView.Dependency("minio", "UNKNOWN", "对象存储探测未接入"));
        dependencies.add(probeEngine());
        String overall = dependencies.stream().anyMatch(d -> "DOWN".equals(d.status())) ? "DOWN" : "UP";
        return HealthView.of("pansophy-backend", overall, dependencies);
    }

    private HealthView.Dependency probeMysql() {
        try (Connection connection = dataSource.getConnection()) {
            boolean valid = connection.isValid(2);
            return valid
                    ? new HealthView.Dependency("mysql", "UP", "连接有效")
                    : new HealthView.Dependency("mysql", "DOWN", "连接校验失败");
        } catch (Exception e) {
            return new HealthView.Dependency("mysql", "DOWN", e.getClass().getSimpleName());
        }
    }

    private HealthView.Dependency probeRedis() {
        try {
            String pong = redisTemplate.getConnectionFactory().getConnection().ping();
            return "PONG".equalsIgnoreCase(pong)
                    ? new HealthView.Dependency("redis", "UP", "PONG")
                    : new HealthView.Dependency("redis", "DOWN", "异常响应");
        } catch (Exception e) {
            return new HealthView.Dependency("redis", "DOWN", e.getClass().getSimpleName());
        }
    }

    private HealthView.Dependency probeEngine() {
        Optional<EngineHealth> health = engineClient.health();
        if (health.isEmpty()) {
            return new HealthView.Dependency("engine", "DOWN", "引擎不可达或超时");
        }
        // 引擎存活但模型 API 配置缺失时，问答与入库必然不可用，按 DOWN 报出缺失变量名便于直接修复
        List<String> missing = health.get().missingModelConfig();
        if (!missing.isEmpty()) {
            return new HealthView.Dependency("engine", "DOWN",
                    "模型 API 配置缺失：" + String.join("、", missing));
        }
        return new HealthView.Dependency("engine", "UP", "引擎响应正常");
    }
}
