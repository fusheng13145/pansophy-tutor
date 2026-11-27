package com.pansophy.tutor.kb.service;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import org.springframework.util.StringUtils;

import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Locale;

/**
 * 上传文件的内容可信度校验（T6.20 / 需求 7.2）：文件名净化、容器魔数比对、内容摘要。
 *
 * <p><b>边界</b>：魔数只说明"文件头像声明的类型"，不等于内容安全——docx/xlsx 本质是 ZIP，
 * 任意 ZIP 改名即可通过魔数。因此本类只负责"不是明显伪装"，真正的威胁（宏、畸形结构）由解析器
 * 拒绝后置 `FAILED` 暴露，不在此处冒充病毒扫描能力。</p>
 */
public final class UploadIntegrity {

    /** 文件名长度上限（列宽 255，留余量并兼容导出）。 */
    private static final int MAX_NAME_LENGTH = 150;

    private static final byte[] PDF_HEADER = {'%', 'P', 'D', 'F'};
    private static final byte[] ZIP_HEADER = {'P', 'K', 0x03, 0x04};

    private UploadIntegrity() {
    }

    /**
     * 净化文件名：只保留最后一段路径分量、去掉控制字符、限长。
     *
     * <p>即使对象键已是 UUID（不落用户文件名），文件名仍会入库并回显到前端与导出，故必须净化，
     * 否则 {@code ../../etc/passwd} 这类值会原样出现在界面与审计里。</p>
     *
     * @throws BusinessException 文件名为空或仅剩非法字符
     */
    public static String sanitizeFileName(String raw) {
        if (raw == null) {
            return "未命名";
        }
        String name = raw.trim();
        int slash = Math.max(name.lastIndexOf('/'), name.lastIndexOf('\\'));
        if (slash >= 0) {
            name = name.substring(slash + 1);
        }
        // 去掉控制字符（含 NUL、换行）与首尾空白，避免污染日志与响应
        name = name.replaceAll("\\p{Cntrl}", "").trim();
        if (!StringUtils.hasText(name) || ".".equals(name) || "..".equals(name)) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "文件名无效");
        }
        if (name.length() > MAX_NAME_LENGTH) {
            int dot = name.lastIndexOf('.');
            String suffix = dot > 0 ? name.substring(dot) : "";
            int baseLength = MAX_NAME_LENGTH - suffix.length();
            name = name.substring(0, Math.max(1, baseLength)) + suffix;
        }
        return name;
    }

    /** 计算 SHA-256 摘要（小写十六进制），用于分片与合并总摘要。 */
    public static String sha256(byte[] content) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            return HexFormat.of().formatHex(digest.digest(content));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("JDK 缺少 SHA-256 实现", e);
        }
    }

    /**
     * 校验内容与扩展名是否相符。
     *
     * <p>TXT 没有稳定文件头，只能拒绝"含 NUL 的二进制伪装"；PDF 要求头部 {@code %PDF}；
     * DOCX 是 ZIP 容器，要求本地文件头 {@code PK\x03\x04}。</p>
     *
     * @throws BusinessException 内容与扩展名不符
     */
    public static void verifyContainer(String fileName, byte[] content) {
        if (content == null || content.length == 0) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "上传文件为空");
        }
        String suffix = suffixOf(fileName);
        switch (suffix) {
            case "pdf" -> {
                if (!startsWith(content, PDF_HEADER)) {
                    throw new BusinessException(ErrorCode.BAD_REQUEST,
                            "文件内容与扩展名不符：缺少 PDF 文件头，请确认文件真实格式");
                }
            }
            case "docx" -> {
                if (!startsWith(content, ZIP_HEADER)) {
                    throw new BusinessException(ErrorCode.BAD_REQUEST,
                            "文件内容与扩展名不符：DOCX 应为 ZIP 容器，请确认文件真实格式");
                }
            }
            case "txt" -> {
                if (containsNul(content)) {
                    throw new BusinessException(ErrorCode.BAD_REQUEST,
                            "文本文件含二进制内容，不予接收");
                }
            }
            default -> throw new BusinessException(ErrorCode.BAD_REQUEST, "仅支持 PDF、DOCX、TXT 格式");
        }
    }

    /** 小写后缀，不含点；无后缀返回空串。 */
    public static String suffixOf(String fileName) {
        if (fileName == null) {
            return "";
        }
        int dot = fileName.lastIndexOf('.');
        if (dot < 0) {
            return "";
        }
        return fileName.substring(dot + 1).toLowerCase(Locale.ROOT);
    }

    private static boolean startsWith(byte[] content, byte[] prefix) {
        if (content.length < prefix.length) {
            return false;
        }
        for (int i = 0; i < prefix.length; i++) {
            if (content[i] != prefix[i]) {
                return false;
            }
        }
        return true;
    }

    private static boolean containsNul(byte[] content) {
        for (byte b : content) {
            if (b == 0) {
                return true;
            }
        }
        return false;
    }
}
