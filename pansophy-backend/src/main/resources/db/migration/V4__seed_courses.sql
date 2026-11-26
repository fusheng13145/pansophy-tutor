-- ====================================================================
-- V4：样例课程《计算机网络》及其章节种子
-- --------------------------------------------------------------------
-- 用途：打通文档上传的 course_id 归属外键，供本地开发与演示闭环直接选择课程 / 章节。
-- owner 指向种子教师账号 teacher；课程编号 CS101 唯一。
-- NOT EXISTS 判重：迁移可重复执行，不会重复插入课程或章节。
-- ====================================================================

INSERT INTO courses (name, code, description, owner_id, status)
SELECT '计算机网络', 'CS101', '计算机网络原理与体系结构样例课程', u.id, 'ACTIVE'
FROM (SELECT id FROM users WHERE username = 'teacher') u
WHERE NOT EXISTS (SELECT 1 FROM courses c WHERE c.code = 'CS101');

INSERT INTO chapters (course_id, parent_id, title, order_index)
SELECT c.id, NULL, t.title, t.order_index
FROM courses c
JOIN (
    SELECT '概述与网络体系结构' AS title, 0 AS order_index UNION ALL
    SELECT '物理层',               1 UNION ALL
    SELECT '数据链路层',           2 UNION ALL
    SELECT '网络层',               3 UNION ALL
    SELECT '传输层',               4 UNION ALL
    SELECT '应用层',               5
) t
WHERE c.code = 'CS101'
  AND NOT EXISTS (
      SELECT 1 FROM chapters ch WHERE ch.course_id = c.id AND ch.title = t.title
  );
