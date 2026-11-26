package com.pansophy.tutor.course.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.pansophy.tutor.course.entity.Course;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface CourseMapper extends BaseMapper<Course> {
}
