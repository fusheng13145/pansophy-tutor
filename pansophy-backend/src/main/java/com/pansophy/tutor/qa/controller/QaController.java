package com.pansophy.tutor.qa.controller;

import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.qa.dto.QaAskRequest;
import com.pansophy.tutor.qa.dto.QaAskResponse;
import com.pansophy.tutor.qa.service.QaService;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 智能问答接口（QA-1 / QA-5 / QA-6）：登录用户均可提问；课程归属与检索范围在服务层校验。
 */
@RestController
@RequestMapping("/api/v1/qa")
public class QaController {

    private final QaService qaService;

    public QaController(QaService qaService) {
        this.qaService = qaService;
    }

    @PostMapping("/ask")
    public ApiResponse<QaAskResponse> ask(@Valid @RequestBody QaAskRequest request) {
        return ApiResponse.ok(qaService.ask(request));
    }
}
