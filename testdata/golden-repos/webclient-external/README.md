# Golden Repo: webclient-external

## Purpose
Spring Boot application using WebClient to call an external HTTP endpoint.

## Expected Analysis Results
- **Nodes**: 1 Repository, 1 Service (this app), 1 ExternalSystem node
- **Edges**: 1 CALLS edge to ExternalSystem
- **Evidence**: WebClient.create("https://...") with explicit URL

## Files to Create (Phase 1)
- `pom.xml` — Spring Boot + spring-webflux dependency
- `src/main/resources/application.yml` — spring.application.name
- `src/main/java/com/example/demo/DemoApplication.java` — @SpringBootApplication
- `src/main/java/com/example/demo/client/ExternalApiClient.java` — WebClient.create("https://api.example.com")

## Test Assertions
- Service node detected for this application
- ExternalSystem node created for api.example.com
- CALLS edge from service to external system
