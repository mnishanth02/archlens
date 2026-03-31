package com.example.report.client;

import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;

@Component
public class DataFetcher {

    private final RestTemplate restTemplate;

    public DataFetcher() {
        this.restTemplate = new RestTemplate();
    }

    /**
     * Fetches data from a dynamically-resolved host.
     * This pattern is intentionally ambiguous — the target service
     * cannot be determined statically from config alone.
     */
    public Object fetchData(String host) {
        return restTemplate.getForObject(
                "http://" + host + "/data", Object.class);
    }
}
