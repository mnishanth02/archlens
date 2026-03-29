package com.example.payment.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;

@Service
public class InvoiceService {

    private final RestTemplate restTemplate;

    @Value("${clients.invoice.base-url}")
    private String invoiceBaseUrl;

    public InvoiceService(RestTemplate restTemplate) {
        this.restTemplate = restTemplate;
    }

    public Object getInvoice(String id) {
        return restTemplate.getForObject(invoiceBaseUrl + "/invoices/" + id, Object.class);
    }
}
