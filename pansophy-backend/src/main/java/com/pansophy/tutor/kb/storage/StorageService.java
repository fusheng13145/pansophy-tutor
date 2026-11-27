package com.pansophy.tutor.kb.storage;

/**
 * 文件存储抽象：生产走 MinIO 对象存储，开发 / 离线环境落本地目录；由
 * {@code app.storage.provider} 选择实现，业务层只依赖该接口。
 */
public interface StorageService {

    /**
     * 存储文件内容。
     *
     * @param originalFileName 原始文件名（仅用于推断扩展名，不直接作为落盘路径）
     * @param content          文件字节
     * @return 对象键，供后续下载 / 删除使用
     */
    String store(String originalFileName, byte[] content);

    /**
     * 读取对象内容；分片合并与后续下载回溯使用。
     *
     * @throws com.pansophy.tutor.common.exception.BusinessException 对象不存在或不可读
     */
    byte[] load(String objectKey);

    /**
     * 删除对象；对象不存在时视为成功。
     */
    void delete(String objectKey);
}
