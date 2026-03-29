# Golden Repo: ambiguous-low-confidence

## Purpose
Application with only environment variable hints and no explicit service configuration.
Tests the low-confidence detection path.

## Expected Analysis Results
- **Nodes**: 1 Repository, 1 Service (inferred)
- **Edges**: Edge with confidence "low"
- **Evidence**: Environment variable name patterns only

## Files to Create (Phase 1)
- `pom.xml` — Minimal Spring Boot project
- `src/main/resources/application.yml` — No explicit service URLs
- `src/main/java/com/example/demo/DemoApplication.java` — @SpringBootApplication
- `src/main/java/com/example/demo/config/AppConfig.java` — @Value("${PAYMENT_SERVICE_URL}") with no default

## Test Assertions
- Service node detected
- Dependency edge inferred from env var name pattern
- Confidence is "low" due to lack of explicit configuration
- Evidence references the environment variable pattern
