package com.example.order.consumer;

import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

@Component
public class ShipmentConsumer {

    @KafkaListener(topics = "shipments-topic", groupId = "order-group")
    public void handleShipment(String message) {
        System.out.println("Received shipment event: " + message);
    }
}
