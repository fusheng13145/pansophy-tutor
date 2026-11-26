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

    private Course requireCourse(Long id) {
        Course course = courseMapper.selectById(id);
        if (course == null) {
            throw new BusinessException(ErrorCode.NOT_FOUND, "课程不存在");
        }
        return course;
    }
}
