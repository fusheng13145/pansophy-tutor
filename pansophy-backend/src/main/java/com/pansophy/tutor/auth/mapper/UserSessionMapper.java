package com.pansophy.tutor.auth.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.pansophy.tutor.auth.entity.UserSession;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface UserSessionMapper extends BaseMapper<UserSession> {
}
