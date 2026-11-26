package com.pansophy.tutor.kb.storage;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;

/**
 * 本地文件系统兜底存储：将文件写入配置目录，对象键为 UUID + 白名单后缀。
 * MinIO 接入后提供独立实现并按配置切换，业务层无需改动。
 */
@Service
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
        String suffix = extractSuffix(originalFileName);
        String objectKey = UUID.randomUUID().toString() + suffix;
        try {
            Files.write(root.resolve(objectKey), content);
        } catch (IOException e) {
            throw new UncheckedIOException("文件写入失败", e);
        }
        return objectKey;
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

    private String extractSuffix(String fileName) {
        if (fileName == null) {
            return "";
        }
        int dot = fileName.lastIndexOf('.');
        if (dot < 0) {
            return "";
        }
        String suffix = fileName.substring(dot).toLowerCase();
        return suffix.matches("\\.[a-z0-9]{1,8}") ? suffix : "";
    }
}
