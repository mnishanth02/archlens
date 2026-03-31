package com.example.media.service;

import com.amazonaws.services.s3.AmazonS3;
import org.springframework.stereotype.Service;

import java.io.InputStream;

@Service
public class S3Service {

    private final AmazonS3 amazonS3;
    private static final String BUCKET_NAME = "my-media-bucket";

    public S3Service(AmazonS3 amazonS3) {
        this.amazonS3 = amazonS3;
    }

    public void uploadFile(String key, InputStream content) {
        amazonS3.putObject(BUCKET_NAME, key, content, null);
    }

    public InputStream downloadFile(String key) {
        return amazonS3.getObject(BUCKET_NAME, key).getObjectContent();
    }
}
