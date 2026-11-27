package com.pansophy.tutor.admin.dto;

import com.pansophy.tutor.admin.entity.SystemConfig;

import java.util.Locale;
import java.util.Set;

/** 系统配置视图：敏感项与非公开项不回显配置值。 */
public record ConfigView(
        String configKey,
        String configGroup,
        Integer sortOrder,
        String configType,
        String description,
        Integer isPublic,
        String value
) {

    private static final Set<String> SENSITIVE_KEYWORDS =
            Set.of("key", "secret", "password", "token", "credential", "apikey");

    public static ConfigView from(SystemConfig config) {
        boolean sensitive = SENSITIVE_KEYWORDS.stream()
                .anyMatch(keyword -> config.getConfigKey().toLowerCase(Locale.ROOT).contains(keyword));
        String value = (!sensitive && Integer.valueOf(1).equals(config.getIsPublic()))
                ? config.getConfigValue()
                : null;
        return new ConfigView(
                config.getConfigKey(),
                config.getConfigGroup(),
                config.getSortOrder(),
                config.getConfigType(),
                config.getDescription(),
                config.getIsPublic(),
                value
        );
    }
}
