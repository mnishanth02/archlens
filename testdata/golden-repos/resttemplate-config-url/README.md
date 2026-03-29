# Golden Repo: resttemplate-config-url

## Purpose
Spring Boot application using RestTemplate with a base URL configured in application.yml.

## Expected Analysis Results
- **Nodes**: 1 Repository, 1 Service (this app), 1 Service (target URL resolves to)
- **Edges**: 1 CALLS edge (medium→high after evidence merge)
- **Evidence**: RestTemplate usage + application.yml base-url configuration

## Files to Create (Phase 1)
- `pom.xml` — Spring Boot + spring-web dependency
- `src/main/resources/application.yml` — spring.application.name + custom base-url property
- `src/main/java/com/example/demo/DemoApplication.java` — @SpringBootApplication
- `src/main/java/com/example/demo/service/OrderService.java` — RestTemplate with @Value base-url

## Test Assertions
- Service node detected with canonical name from spring.application.name
- CALLS edge detected with medium-to-high confidence
- Evidence references both RestTemplate usage and config property
