-- T6.10 配置排序与分组展示：增排序字段，同组内按 sort_order 稳定呈现。
-- 存量配置默认 0，仍按 config_key 兜底排序，不改变现有顺序语义。

ALTER TABLE system_configs
  ADD COLUMN sort_order INT NOT NULL DEFAULT 0 COMMENT '同组排序，越小越靠前' AFTER config_group,
  ADD KEY idx_configs_group_sort (config_group, sort_order);
