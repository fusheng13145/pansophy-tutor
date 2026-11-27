package com.pansophy.tutor.admin.dto;

import com.pansophy.tutor.admin.entity.SystemConfig;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

class ConfigViewTest {

    private SystemConfig config(String key, Integer isPublic, String value) {
        SystemConfig config = new SystemConfig();
        config.setConfigKey(key);
        config.setIsPublic(isPublic);
        config.setConfigValue(value);
        config.setConfigType("STRING");
        return config;
    }

    @Test
    void publicNonSensitiveValueIsReturned() {
        ConfigView view = ConfigView.from(config("llm_provider", 1, "deepseek"));
        assertEquals("deepseek", view.value());
    }

    @Test
    void sensitiveValueIsMasked() {
        for (String key : new String[]{"deepseek_api_key", "minio_secret_key", "db_password", "access_token"}) {
            ConfigView view = ConfigView.from(config(key, 1, "secret-value"));
            assertNull(view.value(), key + " 不应回显");
        }
    }

    @Test
    void nonPublicValueIsMasked() {
        ConfigView view = ConfigView.from(config("internal_toggle", 0, "hidden"));
        assertNull(view.value());
    }

    @Test
    void exposesSortOrderForGroupedRendering() {
        SystemConfig item = config("retrieval_top_k", 1, "5");
        item.setSortOrder(12);

        assertEquals(12, ConfigView.from(item).sortOrder());
    }
}
