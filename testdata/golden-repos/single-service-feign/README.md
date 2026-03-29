# Golden Repo: single-service-feign

## Purpose
Minimal Spring Boot application with a Feign client dependency on another service.

## Expected Analysis Results
- **Nodes**: 1 Repository, 1 Service (this app), 1 Service (target of Feign client)
- **Edges**: 1 CALLS edge (high confidence)
- **Evidence**: @FeignClient annotation with explicit service name

## Files to Create (Phase 1)
- `pom.xml` — Spring Boot + spring-cloud-openfeign dependency
- `src/main/resources/application.yml` — spring.application.name + feign target config
- `src/main/java/com/example/demo/DemoApplication.java` — @SpringBootApplication
- `src/main/java/com/example/demo/client/CustomerClient.java` — @FeignClient("customer-service")

## Test Assertions
- Service node detected with canonical name from spring.application.name
- CALLS edge to "customer-service" with confidence "high"
- Evidence references the @FeignClient annotation file and locator
