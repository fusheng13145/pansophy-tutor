package com.pansophy.tutor.engine;

import com.pansophy.tutor.security.CurrentUser;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.client.RestClient;
import org.springframework.test.web.client.MockRestServiceServer;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.header;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;

class EngineClientTest {

    private EngineClient engineClient;
    private MockRestServiceServer server;

    @BeforeEach
    void setUp() {
        RestClient.Builder builder = RestClient.builder()
                .baseUrl("http://engine:8001")
                .requestFactory(new SimpleClientHttpRequestFactory());
        server = MockRestServiceServer.bindTo(builder).build();
        RestClient restClient = builder.build();
        engineClient = new EngineClient(restClient, "test-internal-key");
    }

    @AfterEach
    void tearDown() {
        SecurityContextHolder.clearContext();
    }

    private void authenticate() {
        CurrentUser user = new CurrentUser(7L, "admin", "ADMIN");
        var authentication = new UsernamePasswordAuthenticationToken(
                user, null, List.of(new SimpleGrantedAuthority("ROLE_ADMIN")));
        SecurityContextHolder.getContext().setAuthentication(authentication);
    }

    @Test
    void getParsesEnvelopeAndForwardsIdentityHeaders() {
        authenticate();
        String envelope = """
                {"code":0,"message":"ok","mode":"FULL","data":{"pong":true},"sources":[]}
                """;
        server.expect(requestTo("http://engine:8001/api/v1/rag/ping"))
                .andExpect(header("X-Internal-Key", "test-internal-key"))
                .andExpect(header("X-User-Id", "7"))
                .andExpect(header("X-Username", "admin"))
                .andExpect(header("X-Role", "ADMIN"))
                .andRespond(withStatus(HttpStatus.OK)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body(envelope));

        EngineEnvelope result = engineClient.get("/api/v1/rag/ping");

        assertEquals(0, result.code());
        assertEquals("FULL", result.mode());
        assertTrue(result.data().get("pong").asBoolean());
        server.verify();
    }

    @Test
    void unavailableEnvelopeThrowsEngineUnavailable() {
        String envelope = """
                {"code":503,"message":"引擎暂时不可用","mode":"UNAVAILABLE","data":null,"sources":[]}
                """;
        server.expect(requestTo("http://engine:8001/api/v1/rag/ping"))
                .andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body(envelope));

        EngineUnavailableException ex = assertThrows(EngineUnavailableException.class,
                () -> engineClient.get("/api/v1/rag/ping"));
        assertEquals(503, ex.getCode());
        server.verify();
    }

    @Test
    void serverErrorThrowsEngineUnavailable() {
        String envelope = """
                {"code":503,"message":"云端大模型配置缺失：LLM_API_KEY","mode":"UNAVAILABLE","data":null,"sources":[]}
                """;
        server.expect(requestTo("http://engine:8001/api/v1/rag/ping"))
                .andRespond(withStatus(HttpStatus.INTERNAL_SERVER_ERROR)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body(envelope));

        EngineUnavailableException ex = assertThrows(EngineUnavailableException.class,
                () -> engineClient.get("/api/v1/rag/ping"));
        // 上游 5xx 的 message 需透出，否则配置类问题会被压成裸状态码
        assertTrue(ex.getMessage().contains("云端大模型配置缺失"));
        server.verify();
    }

    @Test
    void clientErrorThrowsEngineRejected() {
        server.expect(requestTo("http://engine:8001/api/v1/rag/ping"))
                .andRespond(withStatus(HttpStatus.BAD_REQUEST));

        EngineRejectedException ex = assertThrows(EngineRejectedException.class,
                () -> engineClient.get("/api/v1/rag/ping"));
        assertEquals(400, ex.getCode());
        server.verify();
    }

    @Test
    void malformedEnvelopeThrowsEngineExceptionRatherThanUnavailable() {
        server.expect(requestTo("http://engine:8001/api/v1/rag/ping"))
                .andRespond(withStatus(HttpStatus.OK)
                        .contentType(MediaType.TEXT_PLAIN)
                        .body("not a json envelope"));

        assertThrows(EngineException.class,
                () -> engineClient.get("/api/v1/rag/ping"));
        server.verify();
    }

    @Test
    void healthReturnsEmptyWhenEngineUnreachable() {
        EngineClient unreachable = new EngineClient("http://127.0.0.1:1", "", 500, 500);
        assertTrue(unreachable.health().isEmpty());
    }

    @Test
    void healthParsesModelConfigStatus() {
        String body = """
                {"status":"UP","port":8001,"model_config":{"ok":false,"missing":["LLM_API_KEY","EMBEDDING_API_KEY"]}}
                """;
        server.expect(requestTo("http://engine:8001/health"))
                .andRespond(withStatus(HttpStatus.OK)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body(body));

        EngineHealth health = engineClient.health().orElseThrow();

        assertEquals("UP", health.status());
        assertEquals(List.of("LLM_API_KEY", "EMBEDDING_API_KEY"), health.missingModelConfig());
        server.verify();
    }

    @Test
    void postSendsBodyAndParsesEnvelope() {
        String envelope = """
                {"code":0,"message":"ok","mode":"DEGRADED","data":{"echo":"hi"},"sources":[]}
                """;
        server.expect(requestTo("http://engine:8001/api/v1/rag/chat"))
                .andRespond(withStatus(HttpStatus.OK)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body(envelope));

        EngineEnvelope result = engineClient.post("/api/v1/rag/chat", "{\"question\":\"hi\"}");
        assertTrue(result.isDegraded());
        assertEquals("hi", result.data().get("echo").asText());
        server.verify();
    }
}
