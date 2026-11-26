package com.pansophy.tutor.course.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.course.dto.ChapterView;
import com.pansophy.tutor.course.dto.CourseView;
import com.pansophy.tutor.course.entity.Chapter;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.mapper.ChapterMapper;
import com.pansophy.tutor.course.mapper.CourseMapper;
import com.pansophy.tutor.security.CurrentUser;
import com.pansophy.tutor.security.Role;
import com.pansophy.tutor.security.SecurityUtils;
import org.springframework.stereotype.Service;

import java.util.List;

/**
 * 课程与章节基础查询：为文档归属、知识浏览与后续归属校验提供课程 / 章节元数据。
 * 课程与章节的建课、增删改归入教师维护流程，在对应阶段接入。
 */
@Service
public class CourseService {

    private final CourseMapper courseMapper;
    private final ChapterMapper chapterMapper;

    public CourseService(CourseMapper courseMapper, ChapterMapper chapterMapper) {
        this.courseMapper = courseMapper;
        this.chapterMapper = chapterMapper;
    }

    public List<CourseView> listCourses() {
        LambdaQueryWrapper<Course> wrapper = new LambdaQueryWrapper<Course>()
                .orderByAsc(Course::getCreatedAt, Course::getId);
        return courseMapper.selectList(wrapper).stream().map(CourseView::from).toList();
    }

    public CourseView getCourse(Long id) {
        return CourseView.from(requireCourse(id));
    }

    public List<ChapterView> listChapters(Long courseId) {
        requireCourse(courseId);
        LambdaQueryWrapper<Chapter> wrapper = new LambdaQueryWrapper<Chapter>()
                .eq(Chapter::getCourseId, courseId)
                .orderByAsc(Chapter::getOrderIndex, Chapter::getId);
        return chapterMapper.selectList(wrapper).stream().map(ChapterView::from).toList();
    }

    /** 校验课程存在并返回实体（只读场景）。 */
    public Course requireCourseEntity(Long id) {
        return requireCourse(id);
    }

    /**
     * 对象级归属校验：管理员全局可维护；教师仅可维护自己作为 owner 的课程；其余角色拒绝。
     * 通过后返回课程实体，供调用方取课程编号作为图谱 course_ref。
     */
    public Course requireWritableCourse(Long id) {
        Course course = requireCourse(id);
        CurrentUser user = SecurityUtils.currentUser();
        if (user == null) {
            throw new BusinessException(ErrorCode.UNAUTHORIZED, "当前未登录");
        }
        if (Role.ADMIN.name().equals(user.role())) {
            return course;
        }
        if (Role.TEACHER.name().equals(user.role())
                && user.userId() != null && user.userId().equals(course.getOwnerId())) {
            return course;
        }
        throw new BusinessException(ErrorCode.FORBIDDEN, "无权维护该课程的知识图谱");
    }

    private Course requireCourse(Long id) {
        Course course = courseMapper.selectById(id);
        if (course == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "课程不存在");
        }
        return course;
    }

    /**
     * 校验章节归属：章节非空时必须属于指定课程，防止跨课程挂载；章节为空直接放行。
     * 通过后返回章节 ID。
     */
    public Long requireChapterInCourse(Long courseId, Long chapterId) {
        if (chapterId == null) {
            return null;
        }
        Chapter chapter = chapterMapper.selectById(chapterId);
        if (chapter == null || !chapter.getCourseId().equals(courseId)) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "所选章节不属于该课程");
        }
        return chapterId;
    }
}
