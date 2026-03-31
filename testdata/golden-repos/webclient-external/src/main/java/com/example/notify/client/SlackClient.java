package com.example.notify.client;

import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.WebClient;
import reactor.core.publisher.Mono;

@Component
public class SlackClient {

    private final WebClient webClient;

    public SlackClient() {
        this.webClient = WebClient.create("https://hooks.slack.com/services");
    }

    public Mono<String> sendNotification(String channel, String message) {
        return webClient.post()
                .uri("/{channel}", channel)
                .bodyValue(message)
                .retrieve()
                .bodyToMono(String.class);
    }
}
