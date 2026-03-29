# Golden Repo: multi-module-monorepo

## Purpose
Multi-module Maven project with a parent POM and multiple service modules.

## Expected Analysis Results
- **Nodes**: 1 Repository, multiple Service nodes (one per module)
- **Edges**: CONTAINS edges (Repository → Service*)
- **Evidence**: Multiple pom.xml files with parent POM structure

## Files to Create (Phase 1)
- `pom.xml` — Parent POM with modules list
- `service-a/pom.xml` — Child module A
- `service-a/src/main/resources/application.yml` — spring.application.name: service-a
- `service-a/src/main/java/com/example/a/ServiceAApplication.java` — @SpringBootApplication
- `service-b/pom.xml` — Child module B
- `service-b/src/main/resources/application.yml` — spring.application.name: service-b
- `service-b/src/main/java/com/example/b/ServiceBApplication.java` — @SpringBootApplication

## Test Assertions
- Repository node contains multiple service nodes
- Each service detected with correct canonical name
- CONTAINS edges from repository to each service
