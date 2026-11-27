package com.pansophy.tutor.engine;

import com.pansophy.tutor.security.CurrentUser;
import com.pansophy.tutor.security.SecurityUtils;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.HttpServerErrorException;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import java.io.InterruptedIOException;
import java.net.ConnectException;
import java.net.SocketTimeoutException;
import java.util.Map;

/**
 * 后端 → AI 引擎适配层（T4.3）：统一封装协议转换、身份与内部密钥透传、超时控制与异常降级。
 *
 * <p>边界口径：业务服务通过本客户端调用引擎，引擎不反向写入业务数据；引擎不可达或返回
 * UNAVAILABLE 时抛出 {@link EngineUnavailableException}，由全局处理器转 503，不伪装成功。
 */
@Component
public class EngineClient {

    private final RestClient restClient;
    private final RestClient ingestRestClient;
    private final String internalKey;

    @Autowired
    public EngineClient(@Value("${engine.base-url:http://localhost:8001}") String baseUrl,
                        @Value("${engine.internal-key:}") String internalKey,
                        @Value("${engine.connect-timeout-ms:2000}") long connectTimeoutMs,
                        @Value("${engine.read-timeout-ms:3000}") long readTimeoutMs,
                        @Value("${engine.ingest-read-timeout-ms:120000}") long ingestReadTimeoutMs) {
        this(buildClient(baseUrl, connectTimeoutMs, readTimeoutMs),
                buildClient(baseUrl, connectTimeoutMs, ingestReadTimeoutMs), internalKey);
    }

    /** 测试/扩展点构造器：直接注入已配置的 RestClient，普通与入库共用超时。 */
    EngineClient(RestClient restClient, String internalKey) {
        this(restClient, restClient, internalKey);
    }

    /** 测试构造器：按地址与超时构建客户端，入库沿用同一读超时。 */
    EngineClient(String baseUrl, String internalKey, int connectTimeoutMs, int readTimeoutMs) {
        this(buildClient(baseUrl, connectTimeoutMs, readTimeoutMs),
                buildClient(baseUrl, connectTimeoutMs, readTimeoutMs), internalKey);
    }

    /** 测试/扩展点构造器：入库 multipart 可用独立长超时客户端。 */
    EngineClient(RestClient restClient, RestClient ingestRestClient, String internalKey) {
        this.restClient = restClient;
        this.ingestRestClient = ingestRestClient;
        this.internalKey = internalKey;
    }

    private static RestClient buildClient(String baseUrl, long connectTimeoutMs, long readTimeoutMs) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout((int) connectTimeoutMs);
        factory.setReadTimeout((int) readTimeoutMs);
        return RestClient.builder().baseUrl(baseUrl).requestFactory(factory).build();
    }

    /** GET 调用引擎并按统一信封解析。 */
    public EngineEnvelope get(String path) {
        return exchange(path, HttpMethod.GET, null);
    }

    /** POST 调用引擎并按统一信封解析，body 为请求载荷。 */
    public EngineEnvelope post(String path, Object body) {
        return exchange(path, HttpMethod.POST, body);
    }

    /** PUT 调用引擎并按统一信封解析，body 为请求载荷。 */
    public EngineEnvelope put(String path, Object body) {
        return exchange(path, HttpMethod.PUT, body);
    }

    /** DELETE 调用引擎并按统一信封解析。 */
    public EngineEnvelope delete(String path) {
        return exchange(path, HttpMethod.DELETE, null);
    }

    /**
     * 轻量可达性探测：仅判断引擎是否响应，不解析业务信封；供健康状态面板使用。
     * 探测失败返回 {@code false}，不向上抛异常。
     */
    public boolean isReachable() {
        try {
            restClient.get().uri("/health").retrieve().toBodilessEntity();
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /**
     * multipart 表单上传调用引擎：文件字节随表单字段一并提交，按统一信封解析。
     * 用于文档入库编排（ingest），文件由后端读取后直传引擎，引擎不反向访问对象存储。
     */
    public EngineEnvelope postMultipart(String path, byte[] fileBytes, String fileName,
                                        Map<String, Object> formFields) {
        org.springframework.util.MultiValueMap<String, Object> body =
                new org.springframework.util.LinkedMultiValueMap<>();
        body.add("file", new ByteArrayResource(fileBytes) {
            @Override
            public String getFilename() {
                return fileName;
            }
        });
        if (formFields != null) {
            formFields.forEach(body::add);
        }
        ResponseEntity<EngineEnvelope> response;
        try {
            response = ingestRestClient.post().uri(path)
                    .headers(this::applyIdentityHeaders)
                    .contentType(MediaType.MULTIPART_FORM_DATA)
                    .body(body)
                    .retrieve().toEntity(EngineEnvelope.class);
        } catch (ResourceAccessException e) {
            throw new EngineUnavailableException("AI 引擎连接超时或不可达", e);
        } catch (HttpServerErrorException e) {
            throw new EngineUnavailableException("AI 引擎返回上游错误：" + e.getStatusCode().value(), e);
        } catch (HttpClientErrorException e) {
            throw new EngineRejectedException("AI 引擎拒绝请求：" + e.getStatusCode().value(), e);
        } catch (RestClientException e) {
            throw classify(e);
        }
        return unwrap(response);
    }

    private EngineEnvelope exchange(String path, HttpMethod method, Object body) {
        ResponseEntity<EngineEnvelope> response;
        try {
            var request = restClient.method(method).uri(path).headers(this::applyIdentityHeaders);
            var requestWithBody = body != null ? request.body(body) : request;
            response = requestWithBody.retrieve().toEntity(EngineEnvelope.class);
        } catch (ResourceAccessException e) {
            throw new EngineUnavailableException("AI 引擎连接超时或不可达", e);
        } catch (HttpServerErrorException e) {
            throw new EngineUnavailableException("AI 引擎返回上游错误：" + e.getStatusCode().value(), e);
        } catch (HttpClientErrorException e) {
            throw new EngineRejectedException("AI 引擎拒绝请求：" + e.getStatusCode().value(), e);
        } catch (RestClientException e) {
            throw classify(e);
        }
        return unwrap(response);
    }

    /**
     * 兜底分类：连接 / 读写超时、连接中断等 IO 类故障归为引擎不可用（503）；
     * 响应格式不符等契约异常归为 EngineException（502）。超时中断属不可用，不伪装成契约错误。
     */
    private RuntimeException classify(RestClientException e) {
        if (isIoInterruption(e)) {
            return new EngineUnavailableException("AI 引擎连接超时或不可达", e);
        }
        return new EngineException("AI 引擎响应异常：" + e.getMessage(), e);
    }

    private boolean isIoInterruption(Throwable e) {
        Throwable cause = e;
        while (cause != null) {
            if (cause instanceof SocketTimeoutException
                    || cause instanceof InterruptedIOException
                    || cause instanceof ConnectException) {
                return true;
            }
            cause = cause.getCause();
        }
        return false;
    }

    private void applyIdentityHeaders(HttpHeaders headers) {
        if (internalKey != null && !internalKey.isBlank()) {
            headers.set("X-Internal-Key", internalKey);
        }
        CurrentUser currentUser = SecurityUtils.currentUser();
        if (currentUser != null) {
            headers.set("X-User-Id", String.valueOf(currentUser.userId()));
            headers.set("X-Username", currentUser.username());
            headers.set("X-Role", currentUser.role());
        }
    }

    private EngineEnvelope unwrap(ResponseEntity<EngineEnvelope> response) {
        EngineEnvelope envelope = response.getBody();
        if (envelope == null) {
            throw new EngineException("AI 引擎响应为空");
        }
        if (envelope.isUnavailable()) {
            throw new EngineUnavailableException(
                    "AI 引擎处于不可用状态：" + (envelope.message() == null ? "" : envelope.message()));
        }
        return envelope;
    }
}
