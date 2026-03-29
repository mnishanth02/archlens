# Golden Repo: cloud-resource-stub

## Purpose
Application with references to cloud resources (S3, Lambda, API Gateway).
Tests detection of cloud resource dependencies.

## Expected Analysis Results
- **Nodes**: 1 Repository, 1 Service, CloudResource nodes
- **Edges**: USES_CLOUD_RESOURCE edges
- **Evidence**: Config patterns, ARN-like strings

## Files to Create (Phase 1)
- `pom.xml` — Spring Boot + AWS SDK dependencies
- `src/main/resources/application.yml` — spring.application.name + AWS config with ARN references
- `src/main/java/com/example/demo/DemoApplication.java` — @SpringBootApplication
- `src/main/java/com/example/demo/service/StorageService.java` — S3 client usage with bucket ARN

## Test Assertions
- Service node detected
- CloudResource nodes created for referenced AWS resources
- USES_CLOUD_RESOURCE edges from service to cloud resources
- Evidence references the ARN patterns and SDK usage
