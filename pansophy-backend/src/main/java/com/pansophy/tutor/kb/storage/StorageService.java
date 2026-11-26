package com.pansophy.tutor.kb.storage;

/**
 * 文件存储抽象：首版本地文件系统兜底，后续可切换 MinIO；业务层只依赖该接口，不感知落盘位置。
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
     * 删除对象；对象不存在时视为成功。
     */
    void delete(String objectKey);
}
