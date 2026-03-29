# Golden Repo: kafka-producer-consumer

## Purpose
Spring Boot application with Kafka producer (KafkaTemplate) and consumer (@KafkaListener).

## Expected Analysis Results
- **Nodes**: 1 Repository, 1 Service, Kafka topic nodes
- **Edges**: PUBLISHES_TO + CONSUMES_FROM edges
- **Evidence**: KafkaTemplate send() and @KafkaListener annotation

## Files to Create (Phase 1)
- `pom.xml` — Spring Boot + spring-kafka dependency
- `src/main/resources/application.yml` — spring.application.name + kafka bootstrap servers
- `src/main/java/com/example/demo/DemoApplication.java` — @SpringBootApplication
- `src/main/java/com/example/demo/producer/OrderProducer.java` — KafkaTemplate.send("orders-topic", ...)
- `src/main/java/com/example/demo/consumer/OrderConsumer.java` — @KafkaListener(topics = "orders-topic")

## Test Assertions
- Service node detected
- PUBLISHES_TO edge for "orders-topic"
- CONSUMES_FROM edge for "orders-topic"
- Evidence references both producer and consumer source locations
