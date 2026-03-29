# Golden Repo: datasource-postgres

## Purpose
Spring Boot application with PostgreSQL datasource configuration.

## Expected Analysis Results
- **Nodes**: 1 Repository, 1 Service, 1 Database node (PostgreSQL)
- **Edges**: 1 USES_DB edge (high confidence)
- **Evidence**: spring.datasource.url in application.yml

## Files to Create (Phase 1)
- `pom.xml` — Spring Boot + spring-data-jpa + postgresql driver
- `src/main/resources/application.yml` — spring.datasource.url with jdbc:postgresql://
- `src/main/java/com/example/demo/DemoApplication.java` — @SpringBootApplication

## Test Assertions
- Service node detected with canonical name
- Database node created for PostgreSQL
- USES_DB edge with confidence "high"
- Evidence references the datasource URL in config
