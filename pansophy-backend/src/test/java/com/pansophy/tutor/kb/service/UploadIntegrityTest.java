package com.pansophy.tutor.kb.service;

import com.pansophy.tutor.common.exception.BusinessException;
import com.pansophy.tutor.common.exception.ErrorCode;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class UploadIntegrityTest {

    @Test
    void sanitizeKeepsOnlyLastPathSegment() {
        assertEquals("讲义.pdf", UploadIntegrity.sanitizeFileName("../../etc/讲义.pdf"));
        assertEquals("讲义.pdf", UploadIntegrity.sanitizeFileName("C:\\Users\\ASUS\\讲义.pdf"));
    }

    @Test
    void sanitizeStripsControlCharactersAndTrims() {
        assertEquals("讲义.pdf", UploadIntegrity.sanitizeFileName(" 讲\n义\u0000.pdf "));
    }

    @Test
    void sanitizeRejectsBlankAndDotOnlyNames() {
        BusinessException blank = assertThrows(BusinessException.class,
                () -> UploadIntegrity.sanitizeFileName("   "));
        assertEquals(ErrorCode.BAD_REQUEST, blank.getCode());

        assertThrows(BusinessException.class, () -> UploadIntegrity.sanitizeFileName(".."));
        assertThrows(BusinessException.class, () -> UploadIntegrity.sanitizeFileName("."));
    }

    @Test
    void sanitizeTruncatesLongNameButKeepsSuffix() {
        String longName = "a".repeat(300) + ".pdf";
        String safe = UploadIntegrity.sanitizeFileName(longName);

        assertEquals(150, safe.length());
        assertEquals(".pdf", safe.substring(safe.length() - 4));
    }

    @Test
    void sha256IsStableLowerCaseHex() {
        String digest = UploadIntegrity.sha256("abc".getBytes());

        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", digest);
        assertEquals(digest, UploadIntegrity.sha256("abc".getBytes()));
        assertNotEquals(digest, UploadIntegrity.sha256("abd".getBytes()));
    }

    @Test
    void verifyContainerAcceptsPdfAndDocxHeaders() {
        UploadIntegrity.verifyContainer("a.pdf", "%PDF-1.7 content".getBytes());
        UploadIntegrity.verifyContainer("a.docx", new byte[]{'P', 'K', 0x03, 0x04, 0, 0});
        UploadIntegrity.verifyContainer("a.txt", "纯文本内容".getBytes());
    }

    @Test
    void verifyContainerRejectsMasqueradedFiles() {
        BusinessException pdf = assertThrows(BusinessException.class,
                () -> UploadIntegrity.verifyContainer("a.pdf", "plain text".getBytes()));
        assertEquals(ErrorCode.BAD_REQUEST, pdf.getCode());

        BusinessException docx = assertThrows(BusinessException.class,
                () -> UploadIntegrity.verifyContainer("a.docx", "plain text".getBytes()));
        assertEquals(ErrorCode.BAD_REQUEST, docx.getCode());

        BusinessException txt = assertThrows(BusinessException.class,
                () -> UploadIntegrity.verifyContainer("a.txt", new byte[]{1, 0, 2}));
        assertEquals(ErrorCode.BAD_REQUEST, txt.getCode());

        assertThrows(BusinessException.class,
                () -> UploadIntegrity.verifyContainer("a.exe", new byte[]{1}));
    }

    @Test
    void verifyContainerRejectsEmptyContent() {
        BusinessException empty = assertThrows(BusinessException.class,
                () -> UploadIntegrity.verifyContainer("a.pdf", new byte[0]));

        assertEquals(ErrorCode.BAD_REQUEST, empty.getCode());
        assertEquals("上传文件为空", empty.getMessage());
    }

    @Test
    void suffixOfIsLowerCaseAndEmptyWhenMissing() {
        assertEquals("pdf", UploadIntegrity.suffixOf("A.PDF"));
        assertEquals("", UploadIntegrity.suffixOf("noext"));
        assertEquals("", UploadIntegrity.suffixOf(null));
    }
}
