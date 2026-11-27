package com.pansophy.tutor.kb.storage;

import io.minio.BucketExistsArgs;
import io.minio.MakeBucketArgs;
import io.minio.MinioClient;
import io.minio.PutObjectArgs;
import io.minio.RemoveObjectArgs;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class MinioStorageServiceTest {

    private MinioClient client;
    private MinioStorageService service;

    @BeforeEach
    void setUp() {
        client = mock(MinioClient.class);
        service = new MinioStorageService(client, "tutor-uploads");
    }

    @Test
    void createsBucketBeforeFirstWriteAndKeepsWhitelistedSuffix() throws Exception {
        when(client.bucketExists(any(BucketExistsArgs.class))).thenReturn(false);

        String key = service.store("课程讲义.MD", new byte[]{1, 2, 3});

        assertTrue(key.endsWith(".md"), "后缀应小写保留");
        verify(client).makeBucket(any(MakeBucketArgs.class));
        ArgumentCaptor<PutObjectArgs> captor = ArgumentCaptor.forClass(PutObjectArgs.class);
        verify(client).putObject(captor.capture());
        assertEquals("tutor-uploads", captor.getValue().bucket());
        assertEquals(key, captor.getValue().object());
        assertEquals(3, captor.getValue().objectSize());
    }

    @Test
    void reusesExistingBucketAcrossWrites() throws Exception {
        when(client.bucketExists(any(BucketExistsArgs.class))).thenReturn(true);

        service.store("a.txt", new byte[]{1});
        service.store("b.txt", new byte[]{2});

        verify(client, never()).makeBucket(any(MakeBucketArgs.class));
        verify(client, org.mockito.Mockito.times(2)).putObject(any(PutObjectArgs.class));
    }

    @Test
    void deleteRemovesObjectFromConfiguredBucket() throws Exception {
        service.delete("abc.pdf");

        ArgumentCaptor<RemoveObjectArgs> captor = ArgumentCaptor.forClass(RemoveObjectArgs.class);
        verify(client).removeObject(captor.capture());
        assertEquals("tutor-uploads", captor.getValue().bucket());
        assertEquals("abc.pdf", captor.getValue().object());
    }

    @Test
    void writeFailureIsReportedWithoutPretendingSuccess() throws Exception {
        when(client.bucketExists(any(BucketExistsArgs.class))).thenReturn(true);
        when(client.putObject(any(PutObjectArgs.class))).thenThrow(new IllegalStateException("down"));

        IllegalStateException error = assertThrows(IllegalStateException.class,
                () -> service.store("a.txt", new byte[]{1}));
        assertTrue(error.getMessage().contains("对象存储写入失败"));
    }
}
