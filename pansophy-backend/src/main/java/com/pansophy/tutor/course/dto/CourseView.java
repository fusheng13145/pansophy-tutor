package com.pansophy.tutor.course.dto;

import com.pansophy.tutor.course.entity.Course;

import java.time.LocalDateTime;

/** 课程视图，供列表、详情与文档归属选择使用。 */
public record CourseView(
        Long id,
        String name,
        String code,
        String description,
        Long ownerId,
        String status,
        LocalDateTime createdAt
) {

    public static CourseView from(Course course) {
        return new CourseView(
                course.getId(),
                course.getName(),
                course.getCode(),
                course.getDescription(),
                course.getOwnerId(),
                course.getStatus(),
                course.getCreatedAt()
        );
    }
}
