package com.example.storage.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class S3StorageService {

    @Value("${aws.s3.bucket-arn}")
    private String bucketArn;

    public String getBucketArn() {
        return bucketArn;
    }

    public void uploadFile(String key, byte[] data) {
        // AWS S3 upload implementation placeholder
        System.out.println("Uploading to " + bucketArn + " with key " + key);
    }
}
