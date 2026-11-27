package com.pansophy.tutor.kb.storage;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * 本地文件系统存储：开发与离线环境的兜底实现，对象键为 UUID + 白名单后缀。
 * 配置 {@code app.storage.provider=minio} 时由 {@link MinioStorageService} 接管，业务层无感知。
 */
@Service
@ConditionalOnProperty(name = "app.storage.provider", havingValue = "local", matchIfMissing = true)
public class LocalStorageService implements StorageService {

    private final Path root;

    public LocalStorageService(@Value("${app.storage.local-dir:./data/uploads}") String localDir) {
        this.root = Path.of(localDir).toAbsolutePath().normalize();
        try {
            Files.createDirectories(root);
        } catch (IOException e) {
            throw new UncheckedIOException("无法创建本地存储目录：" + root, e);
        }
    }

    @Override
    public String store(String originalFileName, byte[] content) {
        String objectKey = ObjectKeys.newKey(originalFileName);
        try {
            Files.write(root.resolve(objectKey), content);
        } catch (IOException e) {
            throw new UncheckedIOException("文件写入失败", e);
        }
        return objectKey;
    }

    @Override
    public byte[] load(String objectKey) {
        Path target = root.resolve(objectKey).normalize();
        if (!target.startsWith(root)) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "非法对象键");
        }
        try {
            return Files.readAllBytes(target);
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "对象不存在或不可读：" + objectKey);
        }
    }

    @Override
    public void delete(String objectKey) {
        if (objectKey == null || objectKey.isBlank()) {
            return;
        }
        Path target = root.resolve(objectKey).normalize();
        if (!target.startsWith(root)) {
            return;
        }
        try {
            Files.deleteIfExists(target);
        } catch (IOException e) {
            throw new UncheckedIOException("文件删除失败：" + objectKey, e);
        }
    }
}
