package com.example.notify.client;

import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.WebClient;

@Component
public class SlackClient {

    private final WebClient webClient;

    public SlackClient() {
        this.webClient = WebClient.create("https://hooks.slack.com/services");
    }

    public void sendNotification(String message) {
        webClient.post()
                .bodyValue(message)
                .retrieve()
                .bodyToMono(String.class)
                .block();
    }
}
