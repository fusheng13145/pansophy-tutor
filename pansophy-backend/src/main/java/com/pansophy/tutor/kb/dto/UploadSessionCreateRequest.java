package com.pansophy.tutor.kb.dto;

/** 分片上传初始化请求；chunkSize 缺省由服务端取 5MB。 */
public record UploadSessionCreateRequest(
        String fileName,
        Long fileSize,
        Long courseId,
        Long chapterId,
        Integer chunkSize
) {
}
