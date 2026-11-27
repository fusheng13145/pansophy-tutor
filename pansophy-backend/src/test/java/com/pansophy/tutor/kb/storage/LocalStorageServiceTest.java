package com.pansophy.tutor.kb.storage;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class LocalStorageServiceTest {

    @Test
    void storesWithGeneratedKeyAndWhitelistedSuffix(@TempDir Path dir) throws Exception {
        LocalStorageService service = new LocalStorageService(dir.toString());

        String key = service.store("讲义.PDF", new byte[]{1, 2});

        assertTrue(key.matches("[0-9a-f-]{36}\\.pdf"), "对象键应为 UUID + 小写白名单后缀");
        assertArrayEquals(new byte[]{1, 2}, Files.readAllBytes(dir.resolve(key)));
    }

    @Test
    void rejectsSuffixOutsideWhitelist(@TempDir Path dir) {
        LocalStorageService service = new LocalStorageService(dir.toString());

        String key = service.store("archive.verylongext", new byte[]{1});

        assertFalse(key.contains("."), "超长或非白名单后缀不应进入对象键");
    }

    @Test
    void deleteRemovesObjectAndIgnoresTraversalKeys(@TempDir Path dir) throws Exception {
        LocalStorageService service = new LocalStorageService(dir.toString());
        String key = service.store("a.txt", new byte[]{1});
        Path outside = dir.getParent().resolve("outside.txt");
        Files.write(outside, new byte[]{9});

        service.delete(key);
        service.delete("../outside.txt");
        service.delete(null);

        assertFalse(Files.exists(dir.resolve(key)));
        assertTrue(Files.exists(outside), "越界对象键不得删除目录外文件");
        Files.deleteIfExists(outside);
    }
}
