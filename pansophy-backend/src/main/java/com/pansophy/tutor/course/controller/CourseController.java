package com.pansophy.tutor.course.controller;

import com.pansophy.tutor.common.ApiResponse;
import com.pansophy.tutor.course.dto.ChapterView;
import com.pansophy.tutor.course.dto.CourseView;
import com.pansophy.tutor.course.service.CourseService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/** 课程与章节元数据接口：认证用户可见，供文档归属选择与知识浏览。 */
@RestController
@RequestMapping("/api/v1/courses")
public class CourseController {

    private final CourseService courseService;

    public CourseController(CourseService courseService) {
        this.courseService = courseService;
    }

    @GetMapping
    public ApiResponse<List<CourseView>> list() {
        return ApiResponse.ok(courseService.listCourses());
    }

    @GetMapping("/{id}")
    public ApiResponse<CourseView> get(@PathVariable Long id) {
        return ApiResponse.ok(courseService.getCourse(id));
    }

    @GetMapping("/{id}/chapters")
    public ApiResponse<List<ChapterView>> chapters(@PathVariable Long id) {
        return ApiResponse.ok(courseService.listChapters(id));
    }
}
