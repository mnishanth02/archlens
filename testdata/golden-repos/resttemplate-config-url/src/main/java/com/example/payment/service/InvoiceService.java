package com.example.payment.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;

@Service
public class InvoiceService {

    private final RestTemplate restTemplate;
    private final String invoiceBaseUrl;

    public InvoiceService(
            RestTemplate restTemplate,
            @Value("${clients.invoice.base-url}") String invoiceBaseUrl) {
        this.restTemplate = restTemplate;
        this.invoiceBaseUrl = invoiceBaseUrl;
    }

    public Object getInvoice(String invoiceId) {
        return restTemplate.getForObject(
                invoiceBaseUrl + "/invoices/" + invoiceId, Object.class);
    }
}
