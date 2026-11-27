package com.pansophy.tutor.kb.storage;

import io.minio.MinioClient;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * MinIO 客户端装配：仅当 {@code app.storage.provider=minio} 时生效。
 * 凭据缺失时启动即失败，避免静默退回本地存储造成“配置了对象存储却仍落盘”的假象。
 */
@Configuration
@ConditionalOnProperty(name = "app.storage.provider", havingValue = "minio")
public class MinioStorageConfig {

    @Bean
    public MinioClient minioClient(@Value("${minio.endpoint}") String endpoint,
                                   @Value("${minio.access-key}") String accessKey,
                                   @Value("${minio.secret-key}") String secretKey) {
        if (isBlank(endpoint) || isBlank(accessKey) || isBlank(secretKey)) {
            throw new IllegalStateException(
                    "app.storage.provider=minio 时须配置 MINIO_ENDPOINT / MINIO_ACCESS_KEY / MINIO_SECRET_KEY");
        }
        return MinioClient.builder()
                .endpoint(endpoint)
                .credentials(accessKey, secretKey)
                .build();
    }

    private boolean isBlank(String value) {
        return value == null || value.isBlank();
    }
}
