package com.pansophy.tutor.qa.controller;

import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.qa.dto.QaAskRequest;
import com.pansophy.tutor.qa.dto.QaAskResponse;
import com.pansophy.tutor.qa.dto.SessionDetailView;
import com.pansophy.tutor.qa.dto.SessionView;
import com.pansophy.tutor.qa.service.ChatSessionService;
import com.pansophy.tutor.qa.service.QaService;
import com.pansophy.tutor.security.SecurityUtils;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/**
 * 智能问答与会话接口（QA-1 / QA-5 / QA-6 / QA-7）：登录用户均可提问；
 * 会话归属与课程一致性在服务层校验，历史消息按归属隔离。
 */
@RestController
@RequestMapping("/api/v1/qa")
public class QaController {

    private final QaService qaService;
    private final ChatSessionService sessionService;

    public QaController(QaService qaService, ChatSessionService sessionService) {
        this.qaService = qaService;
        this.sessionService = sessionService;
    }

    @PostMapping("/ask")
    public ApiResponse<QaAskResponse> ask(@Valid @RequestBody QaAskRequest request) {
        return ApiResponse.ok(qaService.ask(request));
    }

    /** 当前用户的会话列表。 */
    @GetMapping("/sessions")
    public ApiResponse<List<SessionView>> sessions() {
        return ApiResponse.ok(sessionService.listViews(SecurityUtils.currentUserId()));
    }

    /** 会话详情与完整历史消息。 */
    @GetMapping("/sessions/{sessionId}")
    public ApiResponse<SessionDetailView> sessionDetail(@PathVariable String sessionId) {
        return ApiResponse.ok(sessionService.getDetail(sessionId, SecurityUtils.currentUserId()));
    }

    /** 逻辑删除当前用户的会话。 */
    @DeleteMapping("/sessions/{sessionId}")
    public ApiResponse<Void> deleteSession(@PathVariable String sessionId) {
        sessionService.deleteSession(sessionId, SecurityUtils.currentUserId());
        return ApiResponse.ok(null);
    }
}
