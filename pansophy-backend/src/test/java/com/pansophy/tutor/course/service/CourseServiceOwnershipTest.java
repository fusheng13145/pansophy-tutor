package com.pansophy.tutor.course.service;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import com.pansophy.tutor.course.entity.Course;
import com.pansophy.tutor.course.mapper.ChapterMapper;
import com.pansophy.tutor.course.mapper.CourseMapper;
import com.pansophy.tutor.security.CurrentUser;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class CourseServiceOwnershipTest {

    private CourseMapper courseMapper;
    private CourseService service;

    @BeforeEach
    void setUp() {
        courseMapper = mock(CourseMapper.class);
        ChapterMapper chapterMapper = mock(ChapterMapper.class);
        service = new CourseService(courseMapper, chapterMapper);
    }

    @AfterEach
    void tearDown() {
        SecurityContextHolder.clearContext();
    }

    private void authenticate(Long userId, String role) {
        CurrentUser user = new CurrentUser(userId, "user-" + userId, role);
        var authentication = new UsernamePasswordAuthenticationToken(
                user, null, List.of(new SimpleGrantedAuthority("ROLE_" + role)));
        SecurityContextHolder.getContext().setAuthentication(authentication);
    }

    private Course ownedCourse(Long ownerId) {
        Course course = new Course();
        course.setId(1L);
        course.setCode("CS101");
        course.setOwnerId(ownerId);
        when(courseMapper.selectById(1L)).thenReturn(course);
        return course;
    }

    @Test
    void courseOwnerTeacherIsAllowed() {
        ownedCourse(2L);
        authenticate(2L, "TEACHER");

        Course result = service.requireWritableCourse(1L);
        assertEquals("CS101", result.getCode());
    }

    @Test
    void nonOwnerTeacherIsForbidden() {
        ownedCourse(2L);
        authenticate(9L, "TEACHER");

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.requireWritableCourse(1L));
        assertEquals(ErrorCode.FORBIDDEN, ex.getCode());
    }

    @Test
    void adminIsAllowedGlobally() {
        ownedCourse(2L);
        authenticate(1L, "ADMIN");

        Course result = service.requireWritableCourse(1L);
        assertEquals(1L, result.getId());
    }

    @Test
    void missingCourseIsNotFound() {
        when(courseMapper.selectById(1L)).thenReturn(null);
        authenticate(2L, "TEACHER");

        BusinessException ex = assertThrows(BusinessException.class,
                () -> service.requireWritableCourse(1L));
        assertEquals(ErrorCode.NOT_FOUND, ex.getCode());
    }
}
