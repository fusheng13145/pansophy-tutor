package com.pansophy.tutor.kb.storage;

import java.util.Locale;
import java.util.UUID;

/**
 * 对象键生成：UUID + 白名单后缀。文件名只用于推断后缀，不进入对象键，避免路径穿越与重名覆盖。
 */
final class ObjectKeys {

    private ObjectKeys() {
    }

    static String newKey(String originalFileName) {
        return UUID.randomUUID().toString() + suffixOf(originalFileName);
    }

    static String suffixOf(String fileName) {
        if (fileName == null) {
            return "";
        }
        int dot = fileName.lastIndexOf('.');
        if (dot < 0) {
            return "";
        }
        String suffix = fileName.substring(dot).toLowerCase(Locale.ROOT);
        return suffix.matches("\\.[a-z0-9]{1,8}") ? suffix : "";
    }
}
