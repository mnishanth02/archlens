# Golden Repo: secrets-in-config

## Purpose
Configuration file with an embedded secret (e.g., hardcoded password or API key).
Tests that detect-secrets flags the file and the scanner handles it appropriately.

## Expected Analysis Results
- **Nodes**: 1 Repository, 1 Service
- **Edges**: None (secret detection prevents full analysis)
- **Warnings**: File flagged by detect-secrets, warning in scan_repo_status

## Files to Create (Phase 1)
- `pom.xml` — Spring Boot project
- `src/main/resources/application.yml` — Contains a hardcoded password or API key
- `src/main/java/com/example/demo/DemoApplication.java` — @SpringBootApplication

## Test Assertions
- detect-secrets identifies the secret in application.yml
- scan_repo_status includes a warning about the detected secret
- File with secret is handled safely (skipped or flagged)
