package com.pansophy.tutor.auth.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.pansophy.tutor.auth.entity.User;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface UserMapper extends BaseMapper<User> {
}
