package com.pansophy.tutor.kb.storage;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import io.minio.BucketExistsArgs;
import io.minio.GetObjectArgs;
import io.minio.MakeBucketArgs;
import io.minio.MinioClient;
import io.minio.PutObjectArgs;
import io.minio.RemoveObjectArgs;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Service;

import java.io.ByteArrayInputStream;

/**
 * MinIO 对象存储：文档对象落 S3 兼容存储，桶不存在时首次写入前自动创建。
 * 与 {@link LocalStorageService} 通过 {@code app.storage.provider} 二选一，业务层只依赖 {@link StorageService}。
 */
@Service
@ConditionalOnProperty(name = "app.storage.provider", havingValue = "minio")
public class MinioStorageService implements StorageService {

    private static final String CONTENT_TYPE = "application/octet-stream";

    private final MinioClient client;
    private final String bucket;
    private volatile boolean bucketReady;

    public MinioStorageService(MinioClient client, @Value("${minio.bucket}") String bucket) {
        this.client = client;
        this.bucket = bucket;
    }

    @Override
    public String store(String originalFileName, byte[] content) {
        ensureBucket();
        String objectKey = ObjectKeys.newKey(originalFileName);
        try {
            client.putObject(PutObjectArgs.builder()
                    .bucket(bucket)
                    .object(objectKey)
                    .stream(new ByteArrayInputStream(content), content.length, -1)
                    .contentType(CONTENT_TYPE)
                    .build());
            return objectKey;
        } catch (Exception e) {
            throw new IllegalStateException("对象存储写入失败：" + objectKey, e);
        }
    }

    @Override
    public byte[] load(String objectKey) {
        try {
            return client.getObject(GetObjectArgs.builder().bucket(bucket).object(objectKey).build())
                    .readAllBytes();
        } catch (Exception e) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "对象不存在或不可读：" + objectKey);
        }
    }

    @Override
    public void delete(String objectKey) {
        if (objectKey == null || objectKey.isBlank()) {
            return;
        }
        try {
            client.removeObject(RemoveObjectArgs.builder().bucket(bucket).object(objectKey).build());
        } catch (Exception e) {
            throw new IllegalStateException("对象存储删除失败：" + objectKey, e);
        }
    }

    private void ensureBucket() {
        if (bucketReady) {
            return;
        }
        synchronized (this) {
            if (bucketReady) {
                return;
            }
            try {
                if (!client.bucketExists(BucketExistsArgs.builder().bucket(bucket).build())) {
                    client.makeBucket(MakeBucketArgs.builder().bucket(bucket).build());
                }
                bucketReady = true;
            } catch (Exception e) {
                throw new IllegalStateException("对象存储桶不可用：" + bucket, e);
            }
        }
    }
}
