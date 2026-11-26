-- ====================================================================
-- V3：统一种子账号初始密码为 123456（BCrypt 摘要）
-- --------------------------------------------------------------------
-- 仅更新 V2 写入的三个种子账号；密码为本地演示初始值，部署前应修改。
-- 库内不存明文，此处只存摘要。
-- ====================================================================

UPDATE users SET password_hash = '$2a$10$3nNwiktBVpn5HP8O6WYn5eYqQ7CfvTnp9XajQDfYAREAGYPfIxo5G' WHERE username = 'admin';
UPDATE users SET password_hash = '$2a$10$G3hjKrN7VFdD7gBtqXP4/uklqwsxQiIqtyTQ/c7JqprLtdbyW6DrK' WHERE username = 'teacher';
UPDATE users SET password_hash = '$2a$10$gBa6zPghcJheaAasvPMb.eZxODXuH25wfK7nyEXAla2omX2RdvzRq' WHERE username = 'student';
