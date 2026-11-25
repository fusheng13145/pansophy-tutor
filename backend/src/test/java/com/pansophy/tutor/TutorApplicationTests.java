package com.pansophy.tutor;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 骨架阶段最小测试：不加载 Spring 上下文，避免依赖未就绪的中间件。
 * TODO: 中间件就绪后补充上下文加载与 Mapper/Service 单元测试。
 */
class TutorApplicationTests {

    @Test
    void skeletonPlaceholder() {
        assertTrue(true);
    }
}
