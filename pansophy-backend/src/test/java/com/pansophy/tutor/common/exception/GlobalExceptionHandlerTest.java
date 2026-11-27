package com.pansophy.tutor.common.exception;

import com.pansophy.tutor.common.ApiResponse;
import org.junit.jupiter.api.Test;
import org.springframework.http.ResponseEntity;
import org.springframework.web.multipart.MaxUploadSizeExceededException;

import static org.junit.jupiter.api.Assertions.assertEquals;

class GlobalExceptionHandlerTest {

    private final GlobalExceptionHandler handler = new GlobalExceptionHandler();

    @Test
    void multipartTooLargeMapsTo413() {
        ResponseEntity<ApiResponse<Void>> response =
                handler.handleTooLarge(new MaxUploadSizeExceededException(21L * 1024 * 1024));

        assertEquals(413, response.getStatusCode().value());
        assertEquals(ErrorCode.PAYLOAD_TOO_LARGE, response.getBody().code());
    }

    @Test
    void businessExceptionKeepsItsOwnStatus() {
        ResponseEntity<ApiResponse<Void>> response =
                handler.handleBusiness(new BusinessException(ErrorCode.PAYLOAD_TOO_LARGE, "文件超过 20MB 上限"));

        assertEquals(413, response.getStatusCode().value());
        assertEquals("文件超过 20MB 上限", response.getBody().message());
    }
}
