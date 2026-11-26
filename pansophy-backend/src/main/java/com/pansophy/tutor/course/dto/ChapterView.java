package com.pansophy.tutor.course.dto;

import com.pansophy.tutor.course.entity.Chapter;

/** 章节视图，扁平返回，前端按需按 parentId 组树。 */
public record ChapterView(
        Long id,
        Long courseId,
        Long parentId,
        String title,
        Integer orderIndex
) {

    public static ChapterView from(Chapter chapter) {
        return new ChapterView(
                chapter.getId(),
                chapter.getCourseId(),
                chapter.getParentId(),
                chapter.getTitle(),
                chapter.getOrderIndex()
        );
    }
}
