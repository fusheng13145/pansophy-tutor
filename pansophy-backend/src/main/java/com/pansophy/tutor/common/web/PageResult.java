package com.pansophy.tutor.common.web;

import java.util.List;

/**
 * 通用分页结果：列表记录 + 总数 + 当前页 + 每页条数。
 */
public record PageResult<T>(List<T> records, long total, int page, int size) {

    public static <T> PageResult<T> of(List<T> records, long total, int page, int size) {
        return new PageResult<>(records, total, page, size);
    }
}
