-- ====================================================================
-- V2：首演种子账号（ADMIN / TEACHER / STUDENT 各一）
-- --------------------------------------------------------------------
-- 用途：本地开发与演示闭环可直接登录；生产部署前应修改初始密码或删除种子账号。
-- 密码为 BCrypt 摘要，库内不存明文：
--   admin   / Admin@12345
--   teacher / Teacher@123
--   student / Student@123
-- INSERT IGNORE：账号已存在时跳过，保证迁移可重复执行。
-- ====================================================================

INSERT IGNORE INTO users (username, password_hash, nickname, role, status) VALUES
  ('admin',   '$2a$10$8W9QolJu5aIAxrpxv4hVweXV0p91NrLS88XCJ3UAKMU7gzKV5S2jK', '系统管理员', 'ADMIN',    'ACTIVE'),
  ('teacher', '$2a$10$RYCEYgdLOYi298tSp9QYN.ouUfciYrwEdrYMRLhqQNPA69b.PSP/q', '示例教师',   'TEACHER',  'ACTIVE'),
  ('student', '$2a$10$MY06fHfxl.eYBGcZPObnXuj1bszqSQDrOg4N6Oguwdd7Kp36dTudm', '示例学生',   'STUDENT',  'ACTIVE');
