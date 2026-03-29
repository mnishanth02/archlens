package com.example.gateway.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;

@Configuration
public class AppConfig {

    @Value("${PAYMENT_SERVICE_URL:}")
    private String paymentServiceUrl;

    public String getPaymentServiceUrl() {
        return paymentServiceUrl;
    }
}
