package com.pansophy.tutor.admin.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.pansophy.tutor.admin.dto.AiUsagePage;
import com.pansophy.tutor.admin.dto.AiUsageSummary;
import com.pansophy.tutor.admin.dto.AiUsageView;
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
import com.pansophy.tutor.engine.EngineClient;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;

import javax.sql.DataSource;
import java.sql.Connection;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;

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
    private final DataSource dataSource;
    private final StringRedisTemplate redisTemplate;
    private final EngineClient engineClient;

    public AuditQueryService(OperationLogMapper operationLogMapper,
                             LoginLogMapper loginLogMapper,
                             AiCallLogMapper aiCallLogMapper,
                             SystemConfigMapper systemConfigMapper,
                             DataSource dataSource,
                             StringRedisTemplate redisTemplate,
                             EngineClient engineClient) {
        this.operationLogMapper = operationLogMapper;
        this.loginLogMapper = loginLogMapper;
        this.aiCallLogMapper = aiCallLogMapper;
        this.systemConfigMapper = systemConfigMapper;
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
        LambdaQueryWrapper<AiCallLog> wrapper = new LambdaQueryWrapper<AiCallLog>()
                .eq(userId != null, AiCallLog::getUserId, userId)
                .eq(courseId != null, AiCallLog::getCourseId, courseId)
                .eq(scene != null && !scene.isBlank(), AiCallLog::getScene, scene)
                .ge(from != null, AiCallLog::getCreatedAt, from)
                .le(to != null, AiCallLog::getCreatedAt, to)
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
        try {
            return engineClient.isReachable()
                    ? new HealthView.Dependency("engine", "UP", "引擎响应正常")
                    : new HealthView.Dependency("engine", "DOWN", "引擎不可达或超时");
        } catch (Exception e) {
            return new HealthView.Dependency("engine", "DOWN", e.getClass().getSimpleName());
        }
    }
}
