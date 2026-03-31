# Phase 4 — Stream C: CI Hardening & Testing

> **Stream**: C (CI Hardening & Testing)
> **Phase**: 4 (Production Readiness)
> **Owner**: CI pipeline, test infrastructure, frontend bundle optimization
> **Prerequisite**: Phase 3 complete, CI pipeline green on main
> **Parent**: [Phase 4 Overview](./phase-4-overview.md)

---

## 1. Stream Summary

Stream C builds the safety net that validates all other Phase 4 streams and defends the codebase against regressions going forward. It addresses five gaps:

1. **Coverage enforcement** — `pytest-cov` and vitest coverage providers are installed but no thresholds exist. The CI pipeline runs tests without `--cov` flags, so regressions in test coverage go undetected.
2. **Golden repo fixtures** — All 9 fixture repos under `testdata/golden-repos/` contain only a `README.md`. The 22 golden pipeline tests in `tests/golden/test_analysis_pipeline.py` cannot pass until real Spring Boot project files are created.
3. **Integration tests** — The `tests/integration/` directory is empty. Critical backend flows (scan lifecycle, worker recovery, rescan semantics) have zero integration test coverage.
4. **CI pipeline hardening** — No compose-level smoke test, no dependency audit (`pip audit`, `pnpm audit`), and no coverage-gated failure in the workflow.
5. **Frontend code splitting** — `router.tsx` statically imports all three page components. Route-level `React.lazy()` splitting is needed to reduce the initial bundle size.

Completing this stream means the CI pipeline will:
- Reject PRs that drop backend coverage below 80% on targeted modules or frontend coverage below 70%
- Run all 22 golden pipeline tests against real fixture data
- Exercise worker recovery, scan CRUD, and rescan logic in integration tests
- Verify the full Docker Compose stack starts and passes health checks
- Audit Python and Node dependencies for known vulnerabilities

---

## 2. Deliverables

| # | Deliverable | File(s) | Type |
|---|---|---|---|
| 1 | Coverage enforcement — backend | `apps/api/pyproject.toml` | Modify |
| 2 | Coverage enforcement — frontend | `apps/web/vitest.config.ts` | Modify |
| 3 | Coverage flags + failure in CI | `.github/workflows/ci.yml` (backend job) | Modify |
| 4 | Coverage flags + failure in CI | `.github/workflows/ci.yml` (frontend job) | Modify |
| 5 | Compose smoke test job | `.github/workflows/ci.yml` (new `smoke` job) | Modify |
| 6 | Dependency audit job | `.github/workflows/ci.yml` (new `audit` job) | Modify |
| 7 | Golden fixture: single-service-feign | `testdata/golden-repos/single-service-feign/**` | Create |
| 8 | Golden fixture: resttemplate-config-url | `testdata/golden-repos/resttemplate-config-url/**` | Create |
| 9 | Golden fixture: webclient-external | `testdata/golden-repos/webclient-external/**` | Create |
| 10 | Golden fixture: datasource-postgres | `testdata/golden-repos/datasource-postgres/**` | Create |
| 11 | Golden fixture: kafka-producer-consumer | `testdata/golden-repos/kafka-producer-consumer/**` | Create |
| 12 | Golden fixture: multi-module-monorepo | `testdata/golden-repos/multi-module-monorepo/**` | Create |
| 13 | Golden fixture: ambiguous-low-confidence | `testdata/golden-repos/ambiguous-low-confidence/**` | Create |
| 14 | Golden fixture: secrets-in-config | `testdata/golden-repos/secrets-in-config/**` | Create |
| 15 | Golden fixture: cloud-resource-stub | `testdata/golden-repos/cloud-resource-stub/**` | Create |
| 16 | Integration test: scan lifecycle | `apps/api/tests/integration/test_scan_lifecycle.py` | Create |
| 17 | Integration test: worker recovery | `apps/api/tests/integration/test_worker_recovery.py` | Create |
| 18 | Integration test: graph persistence | `apps/api/tests/integration/test_graph_persistence.py` | Create |
| 19 | Frontend route-level code splitting | `apps/web/src/app/router.tsx` | Modify |

---

## 3. CI Pipeline Changes

### 3.1 Current State

The existing `.github/workflows/ci.yml` has 4 jobs:

| Job | Steps | Gap |
|---|---|---|
| `backend` | checkout → Python 3.11 → pip install → ruff → mypy → alembic → pytest | No `--cov`, no `--cov-fail-under` |
| `frontend` | checkout → Node 20 → pnpm → eslint → tsc → vitest | No coverage flag |
| `docker` | checkout → build API image → build Web image | No compose-up health check |
| `contracts` | checkout → Python + Node → OpenAPI drift → client drift → contract tests | No changes needed |

### 3.2 Backend Job — Add Coverage

Replace the existing pytest step:

```yaml
      - name: Run tests with pytest
        working-directory: apps/api
        env:
          ARCHLENS_SETTINGS_ENCRYPTION_KEY: ${{ steps.gen-key.outputs.key }}
        run: python -m pytest --tb=short -q
```

With:

```yaml
      - name: Run tests with coverage
        working-directory: apps/api
        env:
          ARCHLENS_SETTINGS_ENCRYPTION_KEY: ${{ steps.gen-key.outputs.key }}
        run: >
          python -m pytest
          --tb=short -q
          --cov --cov-config=pyproject.toml
          --cov-report=term-missing:skip-covered
          --cov-fail-under=80
```

The `--cov-config=pyproject.toml` flag references the `[tool.coverage.*]` sections added in §4.1. The `--cov-fail-under=80` causes a non-zero exit if coverage of the targeted source modules drops below 80%.

### 3.3 Frontend Job — Add Coverage

Replace the existing test step:

```yaml
      - name: Run tests
        run: pnpm web:test
```

With:

```yaml
      - name: Run tests with coverage
        run: pnpm --filter @archlens/web exec vitest run --coverage
```

The thresholds are configured in `vitest.config.ts` (§4.2). Vitest exits non-zero when thresholds are not met.

### 3.4 New Job — Compose Smoke Test

Add after the `docker` job:

```yaml
  # ──────────────────────────────────────────────
  # Smoke: verify full stack starts via Compose
  # ──────────────────────────────────────────────
  smoke:
    runs-on: ubuntu-latest
    needs: [docker]

    steps:
      - uses: actions/checkout@v4

      - name: Create CI .env file
        run: |
          cat > .env <<'EOF'
          POSTGRES_PASSWORD=ci_smoke_password
          ARCHLENS_DB_URL=postgresql+asyncpg://archlens:ci_smoke_password@db:5432/archlens
          ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://archlens:ci_smoke_password@db:5432/archlens
          ARCHLENS_APP_TOKEN=ci-smoke-token-not-real
          ARCHLENS_SETTINGS_ENCRYPTION_KEY=MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=
          ARCHLENS_LOG_LEVEL=WARNING
          EOF

      - name: Start Compose stack
        run: docker compose up -d --build --wait --wait-timeout 120

      - name: Verify API health
        run: |
          for i in $(seq 1 30); do
            if curl -sf http://localhost:8000/api/v1/health/live; then
              echo "API live endpoint healthy"
              break
            fi
            echo "Waiting for API... ($i/30)"
            sleep 2
          done
          curl -sf http://localhost:8000/api/v1/health/ready || echo "::warning::ready check failed (expected without Bitbucket)"

      - name: Verify Web health
        run: |
          for i in $(seq 1 20); do
            if curl -sf http://localhost:3000/ > /dev/null; then
              echo "Web serving HTML"
              break
            fi
            echo "Waiting for Web... ($i/20)"
            sleep 2
          done
          curl -sf -o /dev/null -w "%{http_code}" http://localhost:3000/

      - name: Show container status
        if: always()
        run: docker compose ps -a

      - name: Dump logs on failure
        if: failure()
        run: docker compose logs --tail=100

      - name: Tear down
        if: always()
        run: docker compose down -v
```

### 3.5 New Job — Dependency Audit

Add as a new independent job:

```yaml
  # ──────────────────────────────────────────────
  # Audit: check for known vulnerabilities
  # ──────────────────────────────────────────────
  audit:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install pip-audit
        run: python -m pip install pip-audit

      - name: Backend dependency audit
        working-directory: apps/api
        run: |
          pip install -e . --quiet
          pip-audit --strict --desc 2>&1 || echo "::warning::pip-audit found vulnerabilities"

      - name: Set up Node.js 20
        uses: actions/setup-node@v4
        with:
          node-version: "20"

      - name: Install pnpm
        uses: pnpm/action-setup@v4
        with:
          version: 10

      - name: Frontend dependency audit
        run: |
          pnpm install --frozen-lockfile
          pnpm audit --prod 2>&1 || echo "::warning::pnpm audit found vulnerabilities"
```

> **Note**: Both audit commands use `::warning::` annotations rather than hard failures. This prevents blocking the pipeline for upstream CVEs we don't control while still surfacing them in PR summaries. Upgrade to hard failure (`--strict` without fallback) once the baseline is clean.

### 3.6 Final CI Job Structure

After all changes, the pipeline will have 6 jobs:

```
backend ───┐
frontend ──┤
docker ────┼── smoke (needs: docker)
contracts ─┤
audit ─────┘
```

`smoke` depends on `docker` to ensure images build first. All other jobs run in parallel.

---

## 4. Coverage Configuration

### 4.1 Backend: `apps/api/pyproject.toml`

Add the following sections after the existing `[tool.pytest.ini_options]` block:

```toml
[tool.coverage.run]
source = ["archlens"]
branch = true
omit = [
    "src/archlens/db/migrations/*",
    "src/archlens/worker_main.py",
    "src/archlens/worker_healthcheck.py",
    "src/archlens/openapi_config.py",
]

[tool.coverage.report]
fail_under = 80
show_missing = true
skip_covered = true
exclude_lines = [
    "pragma: no cover",
    "if TYPE_CHECKING:",
    "if __name__ == .__main__.",
    "@overload",
    "raise NotImplementedError",
    "\\.\\.\\.",
]
```

**Scoping strategy**:
- `source = ["archlens"]` measures all code under `src/archlens/`.
- `omit` excludes:
  - Alembic migration files (auto-generated, not unit-tested)
  - `worker_main.py` — entry-point with signal handler wiring, tested via integration
  - `worker_healthcheck.py` — one-shot healthcheck script
  - `openapi_config.py` — OpenAPI metadata, no logic
- `branch = true` enforces branch coverage, catching untested conditional branches.
- `fail_under = 80` is the target from the development plan for analysis + graph modules.
- `exclude_lines` skips type-checking-only blocks and overload stubs from coverage calculation.

### 4.2 Frontend: `apps/web/vitest.config.ts`

Add `thresholds` inside the existing `coverage` block:

```typescript
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { resolve } from "path";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: true,
    coverage: {
      provider: "v8",
      reporter: ["text", "json", "html"],
      exclude: [
        "node_modules/",
        "src/test/",
        "**/*.d.ts",
        "**/*.config.*",
        "src/main.tsx",
      ],
      thresholds: {
        statements: 70,
        branches: 65,
        functions: 70,
        lines: 70,
      },
    },
  },
  resolve: {
    alias: {
      "@": resolve(__dirname, "./src"),
    },
  },
});
```

**Scoping strategy**:
- The existing `exclude` already filters out test setup, declaration files, config files, and the app entry point.
- `statements: 70` and `lines: 70` match the development plan's 70% target for hooks and utilities.
- `branches: 65` is set 5 points lower because React components often have conditional render paths that are harder to exercise exhaustively.
- `functions: 70` aligns with the overall target.
- The `thresholds` configuration causes `vitest run --coverage` to exit non-zero when any threshold is not met.

---

## 5. Golden Repo Fixture Specifications

Each fixture must produce files that the analysis pipeline's regex patterns and config parsers can detect. The pipeline scans:
- `pom.xml` for Maven build detection, multi-module `<modules>`, and `spring-boot-starter-*` dependencies
- `src/main/resources/application.yml` (or `.yaml`/`.properties`) for `spring.application.name`, JDBC URLs, Kafka config, AWS ARNs
- `src/main/java/**/*.java` for `@FeignClient`, `RestTemplate.*`, `WebClient.create(...)`, `@KafkaListener`, `kafkaTemplate.send(...)`, `@Value("${...}")`, `@SpringBootApplication`

### 5.1 single-service-feign

**Purpose**: Tests `@FeignClient(name = "...")` detection → high-confidence CALLS edge.

**Directory structure**:
```
testdata/golden-repos/single-service-feign/
├── README.md                                         (existing)
├── pom.xml
└── src/
    └── main/
        ├── java/
        │   └── com/example/order/
        │       ├── OrderApplication.java
        │       └── client/
        │           └── CustomerClient.java
        └── resources/
            └── application.yml
```

**File contents**:

`pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>order-service</artifactId>
    <version>0.0.1-SNAPSHOT</version>
    <packaging>jar</packaging>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
        <relativePath/>
    </parent>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
        <dependency>
            <groupId>org.springframework.cloud</groupId>
            <artifactId>spring-cloud-starter-openfeign</artifactId>
        </dependency>
    </dependencies>
</project>
```

`src/main/java/com/example/order/OrderApplication.java`:
```java
package com.example.order;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.cloud.openfeign.EnableFeignClients;

@SpringBootApplication
@EnableFeignClients
public class OrderApplication {
    public static void main(String[] args) {
        SpringApplication.run(OrderApplication.class, args);
    }
}
```

`src/main/java/com/example/order/client/CustomerClient.java`:
```java
package com.example.order.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;

@FeignClient(name = "customer-service")
public interface CustomerClient {
    @GetMapping("/api/customers/{id}")
    Object getCustomer(@PathVariable("id") String id);
}
```

`src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: order-service
server:
  port: 8080
```

**Tests exercising this fixture**:
- `TestClassifyRepo::test_classify_single_service_feign` → framework=spring-boot, build_system=maven, is_multi_module=False
- `TestDetectModules::test_detect_modules_single` → 1 module named "order-service", is_spring_boot=True
- `TestExtractCodeDeps::test_feign_detection` → CALLS edge to "customer-service", high confidence, code evidence
- `TestSecretsDetection::test_clean_repo_no_secrets` → no secrets flagged
- `TestAnalyzeRepoMockDb::test_analyze_repo_feign_mock_db` → full pipeline, framework=spring-boot, 1 module

**Expected analysis output**:
- Nodes: `repo:TEST/single-service-feign`, `svc:order-service`, `svc:customer-service`
- Edges: `svc:order-service → svc:customer-service` (CALLS, high, code evidence: `@FeignClient`)
- Confidence: **high** (direct `@FeignClient(name=...)` match)

---

### 5.2 resttemplate-config-url

**Purpose**: Tests `RestTemplate` + `@Value("${property}")` detection → medium-confidence CALLS edge. Config parsing resolves the property value to a service URL → medium-confidence config-derived CALLS edge.

**Directory structure**:
```
testdata/golden-repos/resttemplate-config-url/
├── README.md                                         (existing)
├── pom.xml
└── src/
    └── main/
        ├── java/
        │   └── com/example/payment/
        │       ├── PaymentApplication.java
        │       └── service/
        │           └── InvoiceService.java
        └── resources/
            └── application.yml
```

**File contents**:

`pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>payment-service</artifactId>
    <version>0.0.1-SNAPSHOT</version>
    <packaging>jar</packaging>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
        <relativePath/>
    </parent>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
    </dependencies>
</project>
```

`src/main/java/com/example/payment/PaymentApplication.java`:
```java
package com.example.payment;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class PaymentApplication {
    public static void main(String[] args) {
        SpringApplication.run(PaymentApplication.class, args);
    }
}
```

`src/main/java/com/example/payment/service/InvoiceService.java`:
```java
package com.example.payment.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;

@Service
public class InvoiceService {

    @Value("${clients.invoice.base-url}")
    private String invoiceBaseUrl;

    private final RestTemplate restTemplate = new RestTemplate();

    public Object getInvoice(String id) {
        return restTemplate.getForObject(invoiceBaseUrl + "/invoices/" + id, Object.class);
    }
}
```

`src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: payment-service
clients:
  invoice:
    base-url: http://invoice-service/api
server:
  port: 8081
```

**Tests exercising this fixture**:
- `TestExtractCodeDeps::test_resttemplate_code_dep` → CALLS edge to "clients.invoice.base-url" (property reference), medium confidence
- `TestConfigParsing::test_resttemplate_config_url` → config parser resolves `clients.invoice.base-url` → `http://invoice-service/api` → CALLS edge to "invoice-service", medium confidence

**Expected analysis output**:
- Nodes: `repo:TEST/resttemplate-config-url`, `svc:payment-service`, `svc:invoice-service`
- Edges: `svc:payment-service → svc:invoice-service` (CALLS, medium, code + config evidence)
- After confidence promotion: if both code and config evidence merge, 2× medium → **high**

---

### 5.3 webclient-external

**Purpose**: Tests `WebClient.create("https://...")` detection → medium-confidence CALLS edge to an ExternalSystem.

**Directory structure**:
```
testdata/golden-repos/webclient-external/
├── README.md                                         (existing)
├── pom.xml
└── src/
    └── main/
        ├── java/
        │   └── com/example/notify/
        │       ├── NotifyApplication.java
        │       └── client/
        │           └── SlackClient.java
        └── resources/
            └── application.yml
```

**File contents**:

`pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>notify-service</artifactId>
    <version>0.0.1-SNAPSHOT</version>
    <packaging>jar</packaging>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
        <relativePath/>
    </parent>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-webflux</artifactId>
        </dependency>
    </dependencies>
</project>
```

`src/main/java/com/example/notify/NotifyApplication.java`:
```java
package com.example.notify;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class NotifyApplication {
    public static void main(String[] args) {
        SpringApplication.run(NotifyApplication.class, args);
    }
}
```

`src/main/java/com/example/notify/client/SlackClient.java`:
```java
package com.example.notify.client;

import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.WebClient;

@Component
public class SlackClient {

    private final WebClient webClient = WebClient.create("https://hooks.slack.com/services");

    public void sendNotification(String payload) {
        webClient.post()
            .bodyValue(payload)
            .retrieve()
            .bodyToMono(String.class)
            .block();
    }
}
```

`src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: notify-service
server:
  port: 8082
```

**Tests exercising this fixture**:
- `TestExtractCodeDeps::test_webclient_external` → CALLS edge to ExternalSystem containing "hooks.slack.com", medium confidence

**Expected analysis output**:
- Nodes: `repo:TEST/webclient-external`, `svc:notify-service`, `ext:hooks.slack.com`
- Edges: `svc:notify-service → ext:hooks.slack.com` (CALLS, medium, code evidence: `WebClient.create`)
- Confidence: **medium** (WebClient with literal URL)

---

### 5.4 datasource-postgres

**Purpose**: Tests JDBC datasource URL parsing → high-confidence USES_DB edge.

**Directory structure**:
```
testdata/golden-repos/datasource-postgres/
├── README.md                                         (existing)
├── pom.xml
└── src/
    └── main/
        ├── java/
        │   └── com/example/catalog/
        │       └── CatalogApplication.java
        └── resources/
            └── application.yml
```

**File contents**:

`pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>catalog-service</artifactId>
    <version>0.0.1-SNAPSHOT</version>
    <packaging>jar</packaging>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
        <relativePath/>
    </parent>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-data-jpa</artifactId>
        </dependency>
        <dependency>
            <groupId>org.postgresql</groupId>
            <artifactId>postgresql</artifactId>
            <scope>runtime</scope>
        </dependency>
    </dependencies>
</project>
```

`src/main/java/com/example/catalog/CatalogApplication.java`:
```java
package com.example.catalog;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class CatalogApplication {
    public static void main(String[] args) {
        SpringApplication.run(CatalogApplication.class, args);
    }
}
```

`src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: catalog-service
  datasource:
    url: jdbc:postgresql://postgres:5432/catalog_db
    username: catalog_user
    password: ${DB_PASSWORD}
server:
  port: 8083
```

**Tests exercising this fixture**:
- `TestClassifyRepo::test_classify_datasource_postgres` → framework=spring-boot, build_system=maven
- `TestConfigParsing::test_datasource_postgres` → USES_DB edge to "catalog_db", target_node_type=Database, high confidence

**Expected analysis output**:
- Nodes: `repo:TEST/datasource-postgres`, `svc:catalog-service`, `db:catalog_db`
- Edges: `svc:catalog-service → db:catalog_db` (USES_DB, high, config evidence: JDBC URL)
- Confidence: **high** (direct JDBC URL in config)

---

### 5.5 kafka-producer-consumer

**Purpose**: Tests `kafkaTemplate.send(...)` and `@KafkaListener(topics = "...")` detection → high-confidence PUBLISHES_TO and CONSUMES_FROM edges.

**Directory structure**:
```
testdata/golden-repos/kafka-producer-consumer/
├── README.md                                         (existing)
├── pom.xml
└── src/
    └── main/
        ├── java/
        │   └── com/example/order/
        │       ├── OrderApplication.java
        │       ├── producer/
        │       │   └── OrderProducer.java
        │       └── consumer/
        │           └── ShipmentConsumer.java
        └── resources/
            └── application.yml
```

**File contents**:

`pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>order-events</artifactId>
    <version>0.0.1-SNAPSHOT</version>
    <packaging>jar</packaging>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
        <relativePath/>
    </parent>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
        <dependency>
            <groupId>org.springframework.kafka</groupId>
            <artifactId>spring-kafka</artifactId>
        </dependency>
    </dependencies>
</project>
```

`src/main/java/com/example/order/OrderApplication.java`:
```java
package com.example.order;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class OrderApplication {
    public static void main(String[] args) {
        SpringApplication.run(OrderApplication.class, args);
    }
}
```

`src/main/java/com/example/order/producer/OrderProducer.java`:
```java
package com.example.order.producer;

import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;

@Component
public class OrderProducer {

    private final KafkaTemplate<String, String> kafkaTemplate;

    public OrderProducer(KafkaTemplate<String, String> kafkaTemplate) {
        this.kafkaTemplate = kafkaTemplate;
    }

    public void publishOrder(String orderId) {
        kafkaTemplate.send("orders-topic", orderId);
    }
}
```

`src/main/java/com/example/order/consumer/ShipmentConsumer.java`:
```java
package com.example.order.consumer;

import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

@Component
public class ShipmentConsumer {

    @KafkaListener(topics = "shipments-topic", groupId = "order-group")
    public void handleShipment(String message) {
        System.out.println("Received shipment: " + message);
    }
}
```

`src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: order-events-service
  kafka:
    bootstrap-servers: kafka:9092
server:
  port: 8084
```

**Tests exercising this fixture**:
- `TestExtractCodeDeps::test_kafka_producer_consumer` →
  - PUBLISHES_TO "orders-topic" (Topic, high confidence)
  - CONSUMES_FROM "shipments-topic" (Topic, high confidence)
- `TestAnalyzeRepoMockDb::test_analyze_repo_kafka_mock_db` → full pipeline, edge_count > 0

**Expected analysis output**:
- Nodes: `repo:TEST/kafka-producer-consumer`, `svc:order-events-service`, `topic:orders-topic`, `topic:shipments-topic`
- Edges:
  - `svc:order-events-service → topic:orders-topic` (PUBLISHES_TO, high, code evidence: `kafkaTemplate.send`)
  - `svc:order-events-service → topic:shipments-topic` (CONSUMES_FROM, high, code evidence: `@KafkaListener`)
- Confidence: both **high** (direct annotation/API matches)

---

### 5.6 multi-module-monorepo

**Purpose**: Tests Maven multi-module detection via `<modules>` in parent POM. Two Spring Boot services in separate module directories.

**Directory structure**:
```
testdata/golden-repos/multi-module-monorepo/
├── README.md                                         (existing)
├── pom.xml                                           (parent POM)
├── service-a/
│   ├── pom.xml
│   └── src/
│       └── main/
│           ├── java/
│           │   └── com/example/a/
│           │       └── ServiceAApplication.java
│           └── resources/
│               └── application.yml
└── service-b/
    ├── pom.xml
    └── src/
        └── main/
            ├── java/
            │   └── com/example/b/
            │       └── ServiceBApplication.java
            └── resources/
                └── application.yml
```

**File contents**:

`pom.xml` (parent):
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>multi-module-parent</artifactId>
    <version>0.0.1-SNAPSHOT</version>
    <packaging>pom</packaging>

    <modules>
        <module>service-a</module>
        <module>service-b</module>
    </modules>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
        <relativePath/>
    </parent>
</project>
```

`service-a/pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>

    <parent>
        <groupId>com.example</groupId>
        <artifactId>multi-module-parent</artifactId>
        <version>0.0.1-SNAPSHOT</version>
    </parent>

    <artifactId>service-a</artifactId>
    <packaging>jar</packaging>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
    </dependencies>
</project>
```

`service-a/src/main/java/com/example/a/ServiceAApplication.java`:
```java
package com.example.a;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class ServiceAApplication {
    public static void main(String[] args) {
        SpringApplication.run(ServiceAApplication.class, args);
    }
}
```

`service-a/src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: service-a
server:
  port: 8090
```

`service-b/pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>

    <parent>
        <groupId>com.example</groupId>
        <artifactId>multi-module-parent</artifactId>
        <version>0.0.1-SNAPSHOT</version>
    </parent>

    <artifactId>service-b</artifactId>
    <packaging>jar</packaging>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
    </dependencies>
</project>
```

`service-b/src/main/java/com/example/b/ServiceBApplication.java`:
```java
package com.example.b;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class ServiceBApplication {
    public static void main(String[] args) {
        SpringApplication.run(ServiceBApplication.class, args);
    }
}
```

`service-b/src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: service-b
server:
  port: 8091
```

**Tests exercising this fixture**:
- `TestClassifyRepo::test_classify_multi_module` → build_system=maven, is_multi_module=True
- `TestDetectModules::test_multi_module_monorepo` → 2 modules: {"service-a", "service-b"}

**Expected analysis output**:
- Nodes: `repo:TEST/multi-module-monorepo`, `svc:service-a`, `svc:service-b`
- Edges: `repo:TEST/multi-module-monorepo → svc:service-a` (CONTAINS), `repo:TEST/multi-module-monorepo → svc:service-b` (CONTAINS)
- Modules: 2 Spring Boot modules detected

---

### 5.7 ambiguous-low-confidence

**Purpose**: Tests `@Value("${PAYMENT_SERVICE_URL:}")` with uppercase env-var-style naming → low-confidence CALLS edge (the `_URL:` suffix pattern with empty default).

**Directory structure**:
```
testdata/golden-repos/ambiguous-low-confidence/
├── README.md                                         (existing)
├── pom.xml
└── src/
    └── main/
        ├── java/
        │   └── com/example/gateway/
        │       ├── GatewayApplication.java
        │       └── config/
        │           └── AppConfig.java
        └── resources/
            └── application.yml
```

**File contents**:

`pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>gateway-service</artifactId>
    <version>0.0.1-SNAPSHOT</version>
    <packaging>jar</packaging>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
        <relativePath/>
    </parent>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
    </dependencies>
</project>
```

`src/main/java/com/example/gateway/GatewayApplication.java`:
```java
package com.example.gateway;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class GatewayApplication {
    public static void main(String[] args) {
        SpringApplication.run(GatewayApplication.class, args);
    }
}
```

`src/main/java/com/example/gateway/config/AppConfig.java`:
```java
package com.example.gateway.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;

@Configuration
public class AppConfig {

    @Value("${PAYMENT_SERVICE_URL:}")
    private String paymentServiceUrl;
}
```

`src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: gateway-service
server:
  port: 8085
```

**Tests exercising this fixture**:
- `TestExtractCodeDeps::test_ambiguous_low_confidence` → CALLS edge to "payment-service" (derived from env var name `PAYMENT_SERVICE_URL`), low confidence

**Expected analysis output**:
- Nodes: `repo:TEST/ambiguous-low-confidence`, `svc:gateway-service`, `svc:payment-service`
- Edges: `svc:gateway-service → svc:payment-service` (CALLS, low, code evidence: env-var `@Value`)
- Confidence: **low** (env-var pattern with empty default — ambiguous reference)

---

### 5.8 secrets-in-config

**Purpose**: Tests `_scrub_secrets()` flagging of hardcoded passwords in config files. The `detect-secrets` library should identify the literal password value.

**Directory structure**:
```
testdata/golden-repos/secrets-in-config/
├── README.md                                         (existing)
├── pom.xml
└── src/
    └── main/
        ├── java/
        │   └── com/example/billing/
        │       └── BillingApplication.java
        └── resources/
            └── application.yml
```

**File contents**:

`pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>billing-service</artifactId>
    <version>0.0.1-SNAPSHOT</version>
    <packaging>jar</packaging>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
        <relativePath/>
    </parent>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-data-jpa</artifactId>
        </dependency>
    </dependencies>
</project>
```

`src/main/java/com/example/billing/BillingApplication.java`:
```java
package com.example.billing;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class BillingApplication {
    public static void main(String[] args) {
        SpringApplication.run(BillingApplication.class, args);
    }
}
```

`src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: billing-service
  datasource:
    url: jdbc:postgresql://postgres:5432/billing_db
    username: billing_user
    password: Sup3rS3cr3tP@ssw0rd!
server:
  port: 8086
```

**Tests exercising this fixture**:
- `TestSecretsDetection::test_secrets_detection` → `_scrub_secrets()` flags `application.yml` containing the hardcoded password

**Expected analysis output**:
- Flagged files: `src/main/resources/application.yml` (or platform-specific path variant)
- The `detect-secrets` `KeywordDetector` and/or `BasicAuthDetector` should flag the `password:` key with literal value

---

### 5.9 cloud-resource-stub

**Purpose**: Tests AWS ARN detection in config files → medium-confidence USES_CLOUD_RESOURCE edges for S3, Lambda, and API Gateway.

**Directory structure**:
```
testdata/golden-repos/cloud-resource-stub/
├── README.md                                         (existing)
├── pom.xml
└── src/
    └── main/
        ├── java/
        │   └── com/example/storage/
        │       ├── StorageApplication.java
        │       └── service/
        │           └── S3StorageService.java
        └── resources/
            └── application.yml
```

**File contents**:

`pom.xml`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>storage-service</artifactId>
    <version>0.0.1-SNAPSHOT</version>
    <packaging>jar</packaging>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
        <relativePath/>
    </parent>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
        <dependency>
            <groupId>software.amazon.awssdk</groupId>
            <artifactId>s3</artifactId>
        </dependency>
    </dependencies>
</project>
```

`src/main/java/com/example/storage/StorageApplication.java`:
```java
package com.example.storage;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class StorageApplication {
    public static void main(String[] args) {
        SpringApplication.run(StorageApplication.class, args);
    }
}
```

`src/main/java/com/example/storage/service/S3StorageService.java`:
```java
package com.example.storage.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class S3StorageService {

    @Value("${aws.s3.bucket-arn}")
    private String bucketArn;

    public String getBucketArn() {
        return bucketArn;
    }
}
```

`src/main/resources/application.yml`:
```yaml
spring:
  application:
    name: storage-service
aws:
  s3:
    bucket-arn: arn:aws:s3:::my-app-uploads
  lambda:
    processor-arn: arn:aws:lambda:us-east-1:123456789012:function:image-processor
  api-gateway:
    endpoint: https://abc123xyz.execute-api.us-east-1.amazonaws.com/prod
server:
  port: 8087
```

**Tests exercising this fixture**:
- `TestCloudResources::test_cloud_resource_detection` →
  - S3: target_name="my-app-uploads", cloud_provider="aws", cloud_resource_type="s3-bucket"
  - Lambda: target_name="image-processor", cloud_provider="aws", cloud_resource_type="lambda"
  - API Gateway: target_name="abc123xyz", cloud_provider="aws", cloud_resource_type="api-gateway"

**Expected analysis output**:
- Nodes: `repo:TEST/cloud-resource-stub`, `svc:storage-service`, `cloud:aws:s3-bucket:my-app-uploads`, `cloud:aws:lambda:image-processor`, `cloud:aws:api-gateway:abc123xyz`
- Edges (all USES_CLOUD_RESOURCE, medium):
  - `svc:storage-service → cloud:aws:s3-bucket:my-app-uploads`
  - `svc:storage-service → cloud:aws:lambda:image-processor`
  - `svc:storage-service → cloud:aws:api-gateway:abc123xyz`

---

## 6. Integration Tests

All integration tests live in `apps/api/tests/integration/` and require a live PostgreSQL instance (provided by the `db_session` fixture in `conftest.py`). They use the existing `test_engine`, `db_session`, `app`, and `client` fixtures.

### 6.1 `test_scan_lifecycle.py`

**Purpose**: Verify scan CRUD operations end-to-end against a real database.

**File path**: `apps/api/tests/integration/test_scan_lifecycle.py`

**Fixtures needed**: `db_session`, `client`

**Test functions**:

```python
class TestScanLifecycle:
    async def test_create_scan_with_explicit_repos(db_session):
        """create_scan with explicit repos creates ScanJob + ScanRepoStatus rows."""
        # Create a scan with 2 explicit repos (no Bitbucket expansion)
        # Assert: ScanJob.status == "queued", total_repos == 2
        # Assert: 2 ScanRepoStatus rows with status == "queued"

    async def test_list_scans_pagination(db_session):
        """list_scans returns paginated results ordered by created_at DESC."""
        # Insert 5 scans
        # Assert page 1 (page_size=2) returns 2 items, total == 5
        # Assert first item is newest

    async def test_get_scan_not_found(db_session):
        """get_scan returns None for nonexistent scan_id."""

    async def test_list_scan_repos_with_status_filter(db_session):
        """list_scan_repos filters by repo status correctly."""
        # Create scan, manually set one repo to "succeeded"
        # Assert: filter by "succeeded" returns 1, filter by "queued" returns rest

    async def test_retry_scan_resets_failed_repos(db_session):
        """retry_scan resets failed repos to queued and increments retries."""
        # Create scan with 3 repos
        # Set 2 to "failed" (manually)
        # Call retry_scan
        # Assert: failed repos now "queued", retries == 1
        # Assert: ScanJob.status == "queued", trigger_type == "retry"

    async def test_retry_scan_respects_max_retries(db_session):
        """retry_scan raises ValueError when all failed repos have retries >= 3."""
        # Create scan, set repo to failed with retries == 3
        # Assert: retry_scan raises ValueError("all failed repos have reached the retry limit")

    async def test_retry_running_scan_raises_conflict(db_session):
        """retry_scan raises ScanConflictError for a running scan."""
        # Create scan, set to "running"
        # Assert: retry_scan raises ScanConflictError
```

### 6.2 `test_worker_recovery.py`

**Purpose**: Verify stale job recovery logic against a real database. The worker's `recover_stale_jobs` function resets in-flight jobs older than 10 minutes.

**File path**: `apps/api/tests/integration/test_worker_recovery.py`

**Fixtures needed**: `db_session`

**Test functions**:

```python
class TestWorkerRecovery:
    async def test_recover_stale_running_repos(db_session):
        """recover_stale_jobs resets running repos older than STALE_THRESHOLD to queued."""
        # Insert ScanJob (running, updated_at = 15 min ago)
        # Insert ScanRepoStatus (running, updated_at = 15 min ago)
        # Call recover_stale_jobs(db_session)
        # Assert: repo status is "queued", scan status is "queued"

    async def test_recover_does_not_touch_fresh_jobs(db_session):
        """recover_stale_jobs leaves recently-updated running jobs alone."""
        # Insert ScanJob (running, updated_at = 2 min ago)
        # Call recover_stale_jobs(db_session)
        # Assert: status still "running"

    async def test_recover_recomputes_counters(db_session):
        """After recovery, scanned/failed counters are recomputed."""
        # Insert scan with 3 repos: 1 succeeded, 1 failed, 1 running-stale
        # Call recover_stale_jobs
        # Assert: scan.scanned == 1, scan.failed == 1 (stale one reset to queued)

    async def test_claim_next_scan_skip_locked(db_session):
        """claim_next_scan atomically claims the oldest queued scan."""
        # Insert 2 queued scans (scan-a older, scan-b newer)
        # Call claim_next_scan
        # Assert: returns scan-a, status == "running"
        # Call claim_next_scan again
        # Assert: returns scan-b

    async def test_claim_next_scan_empty(db_session):
        """claim_next_scan returns None when no queued scans exist."""

    async def test_heartbeat_write_creates_and_updates(db_session):
        """write_heartbeat creates AppSetting on first call, updates on second."""
        # Call write_heartbeat(db_session)
        # Assert: AppSetting "worker_heartbeat" exists with recent timestamp
        # Call again
        # Assert: timestamp updated
```

### 6.3 `test_graph_persistence.py`

**Purpose**: Verify that the analysis pipeline's `_persist_graph_results` function correctly writes nodes, edges, and aliases to the database. Uses a real DB session to validate foreign key constraints and JSONB operations.

**File path**: `apps/api/tests/integration/test_graph_persistence.py`

**Fixtures needed**: `db_session`

**Test functions**:

```python
class TestGraphPersistence:
    async def test_persist_creates_repo_and_service_nodes(db_session):
        """Full pipeline persist creates Repository, Service, and edge nodes."""
        # Run analyze_repo on single-service-feign golden fixture with real db_session
        # Assert: Node exists with type "Repository"
        # Assert: Node exists with type "Service", name "order-service"
        # Assert: Edge exists with type "CALLS", confidence "high"

    async def test_persist_creates_aliases(db_session):
        """Aliases generated during persist are queryable via node_aliases table."""
        # Run analysis, check NodeAlias rows exist for "order-service"
        # Assert: aliases include "order-service", "order"

    async def test_persist_idempotent_on_rerun(db_session):
        """Running persist twice for the same repo does not duplicate nodes/edges."""
        # Run analysis twice with same scan_job_id
        # Assert: node count unchanged, edge count unchanged (upsert behavior)

    async def test_edge_evidence_stored_as_jsonb(db_session):
        """Evidence items on edges are stored as valid JSONB arrays."""
        # Run analysis, fetch Edge
        # Assert: edge.evidence is list of dicts with keys: kind, file, locator, detail, confidence

    async def test_cloud_resource_nodes_created(db_session):
        """Cloud resource analysis creates CloudResource typed nodes."""
        # Run analysis on cloud-resource-stub golden fixture
        # Assert: Nodes with type "CloudResource" exist for S3, Lambda, API Gateway
```

---

## 7. Frontend Code Splitting

### 7.1 Current State

`apps/web/src/app/router.tsx` uses static imports:

```typescript
import { ScansPage } from "@/pages/scans/ScansPage";
import { GraphPage } from "@/pages/graph/GraphPage";
import { SettingsPage } from "@/pages/settings/SettingsPage";
```

### 7.2 Target State

Replace static imports with `React.lazy()` and wrap routes in `<Suspense>`:

```typescript
import { createBrowserRouter, Navigate } from "react-router-dom";
import { Suspense, lazy } from "react";
import { AppLayout } from "@/components/layout/AppLayout";
import { AuthGate } from "@/features/auth/AuthGate";
import { LoginPage } from "@/features/auth/LoginPage";

const ScansPage = lazy(() =>
  import("@/pages/scans/ScansPage").then((m) => ({ default: m.ScansPage }))
);
const GraphPage = lazy(() =>
  import("@/pages/graph/GraphPage").then((m) => ({ default: m.GraphPage }))
);
const SettingsPage = lazy(() =>
  import("@/pages/settings/SettingsPage").then((m) => ({
    default: m.SettingsPage,
  }))
);

export const router = createBrowserRouter([
  {
    path: "/login",
    element: <LoginPage />,
  },
  {
    path: "/",
    element: (
      <AuthGate>
        <AppLayout />
      </AuthGate>
    ),
    children: [
      {
        index: true,
        element: <Navigate to="/scans" replace />,
      },
      {
        path: "scans",
        element: (
          <Suspense fallback={<div className="p-8 text-muted-foreground">Loading…</div>}>
            <ScansPage />
          </Suspense>
        ),
      },
      {
        path: "graph",
        element: (
          <Suspense fallback={<div className="p-8 text-muted-foreground">Loading…</div>}>
            <GraphPage />
          </Suspense>
        ),
      },
      {
        path: "settings",
        element: (
          <Suspense fallback={<div className="p-8 text-muted-foreground">Loading…</div>}>
            <SettingsPage />
          </Suspense>
        ),
      },
    ],
  },
]);
```

**Key decisions**:
- `LoginPage`, `AuthGate`, and `AppLayout` remain statically imported — they are needed for the initial render and auth check.
- Each lazy import uses `.then((m) => ({ default: m.ScansPage }))` to handle named exports from page modules.
- The fallback uses existing Tailwind utility classes (`p-8`, `text-muted-foreground`) for consistency.
- Each route gets its own `<Suspense>` boundary so one slow page doesn't block others.

---

## 8. File Inventory

| # | File | Action | Risk | Notes |
|---|---|---|---|---|
| 1 | `.github/workflows/ci.yml` | Modify | 🟡 Medium | Adding coverage flags, 2 new jobs. Must not break 4 existing jobs. |
| 2 | `apps/api/pyproject.toml` | Modify | 🟡 Medium | Adding `[tool.coverage.*]` sections. Wrong `fail_under` could break CI. |
| 3 | `apps/web/vitest.config.ts` | Modify | 🟡 Medium | Adding thresholds. Too-high threshold could break CI. |
| 4 | `testdata/golden-repos/single-service-feign/**` | Create (5 files) | 🟢 Low | New test data, additive. |
| 5 | `testdata/golden-repos/resttemplate-config-url/**` | Create (5 files) | 🟢 Low | New test data, additive. |
| 6 | `testdata/golden-repos/webclient-external/**` | Create (5 files) | 🟢 Low | New test data, additive. |
| 7 | `testdata/golden-repos/datasource-postgres/**` | Create (4 files) | 🟢 Low | New test data, additive. |
| 8 | `testdata/golden-repos/kafka-producer-consumer/**` | Create (6 files) | 🟢 Low | New test data, additive. |
| 9 | `testdata/golden-repos/multi-module-monorepo/**` | Create (9 files) | 🟢 Low | New test data, additive. |
| 10 | `testdata/golden-repos/ambiguous-low-confidence/**` | Create (5 files) | 🟢 Low | New test data, additive. |
| 11 | `testdata/golden-repos/secrets-in-config/**` | Create (4 files) | 🟢 Low | New test data, additive. |
| 12 | `testdata/golden-repos/cloud-resource-stub/**` | Create (5 files) | 🟢 Low | New test data, additive. |
| 13 | `apps/api/tests/integration/test_scan_lifecycle.py` | Create | 🟢 Low | New test file, additive. |
| 14 | `apps/api/tests/integration/test_worker_recovery.py` | Create | 🟢 Low | New test file, additive. |
| 15 | `apps/api/tests/integration/test_graph_persistence.py` | Create | 🟡 Medium | Runs real pipeline against DB — needs golden fixtures. |
| 16 | `apps/web/src/app/router.tsx` | Modify | 🟡 Medium | Changes route imports — could affect loading if lazy paths wrong. |

**Total**: 3 modified files, ~53 created files, 0 deleted files.

---

## 9. Verification Checklist

### 9.1 Coverage Enforcement

- [ ] `cd apps/api && python -m pytest --cov --cov-config=pyproject.toml --cov-report=term-missing:skip-covered --cov-fail-under=80` passes locally
- [ ] `cd apps/web && pnpm exec vitest run --coverage` passes locally with thresholds met
- [ ] CI backend job exits non-zero if coverage drops below 80%
- [ ] CI frontend job exits non-zero if coverage drops below 70%

### 9.2 Golden Repo Fixtures

- [ ] `ls testdata/golden-repos/*/pom.xml` returns 9 + 2 child module POMs (11 total)
- [ ] `cd apps/api && python -m pytest tests/golden/ -v` — all 22 tests pass
- [ ] Each `_classify_repo` test detects the correct framework and build system
- [ ] Each `_extract_code_dependencies` test finds the expected edges with correct confidence
- [ ] `_scrub_secrets` correctly flags `secrets-in-config/src/main/resources/application.yml`
- [ ] `_detect_cloud_resources` finds all 3 AWS resources in `cloud-resource-stub`

### 9.3 Integration Tests

- [ ] `cd apps/api && python -m pytest tests/integration/ -v` — all tests pass against test Postgres
- [ ] Scan lifecycle tests exercise create → list → retry → conflict paths
- [ ] Worker recovery tests verify stale job reset and counter recomputation
- [ ] Graph persistence tests verify nodes, edges, and aliases are written correctly

### 9.4 Compose Smoke Test

- [ ] `docker compose up -d --build --wait` starts all 4 services (db, api, worker, web)
- [ ] `curl http://localhost:8000/api/v1/health/live` returns 200
- [ ] `curl http://localhost:3000/` returns HTML
- [ ] CI `smoke` job passes in GitHub Actions

### 9.5 Dependency Audit

- [ ] `pip-audit --strict --desc` runs without crashing (warnings are acceptable)
- [ ] `pnpm audit --prod` runs without crashing (warnings are acceptable)
- [ ] CI `audit` job produces annotations visible in PR summary

### 9.6 Frontend Code Splitting

- [ ] `pnpm --filter @archlens/web build` succeeds
- [ ] Build output shows separate chunks for ScansPage, GraphPage, SettingsPage
- [ ] `pnpm --filter @archlens/web exec tsc -b --noEmit` passes (no type errors)
- [ ] `pnpm web:test` passes (no import resolution failures)
- [ ] Manual verification: navigate to `/scans`, `/graph`, `/settings` — each loads correctly

---

## 10. Gotchas & Warnings

### 10.1 Coverage Threshold Calibration

The 80% backend and 70% frontend thresholds are targets from the development plan. **Before enforcing in CI, run coverage locally to verify the current baseline**:
```bash
cd apps/api && python -m pytest --cov --cov-config=pyproject.toml --cov-report=term-missing
```
If current coverage is significantly below threshold, either:
- Temporarily set `fail_under` to current level + 5% and ratchet up over time
- Add targeted tests to bring coverage above threshold before merging

### 10.2 Golden Repo Regex Sensitivity

The pipeline's regex patterns are compiled at module load time in `pipeline.py`. Fixture files must match these patterns **exactly**:
- `@FeignClient(name = "customer-service")` — spaces around `=` must match the regex
- `kafkaTemplate.send("orders-topic"` — the method name and quote style must match
- `WebClient.create("https://...")` — the `https://` prefix matters for URL extraction
- `@Value("${PAYMENT_SERVICE_URL:}")` — the `_URL:}` suffix triggers the env-var pattern

**Tip**: If a golden test fails, print the actual regex match groups from the pipeline to debug.

### 10.3 detect-secrets Behavior

The `_scrub_secrets()` function uses `detect-secrets` which may behave differently across versions. The test in `TestSecretsDetection::test_secrets_detection` has a defensive assertion:
```python
if flagged:
    assert any(yml_path in f or yml_path_unix in f for f in flagged)
```
This means if `detect-secrets` doesn't flag the password (e.g., due to plugin config), the test still passes. The `secrets-in-config` fixture uses `Sup3rS3cr3tP@ssw0rd!` which should trigger `KeywordDetector` on the `password:` key.

### 10.4 Integration Tests Require Live Postgres

Integration tests in `tests/integration/` need a running PostgreSQL instance with the test database. They will fail in environments without Postgres. The CI pipeline's `backend` job already provisions a `postgres:15` service container, so this is handled. Locally, developers need `docker run -d -p 5432:5432 -e POSTGRES_DB=archlens_test -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres postgres:15`.

### 10.5 Compose Smoke Test Timing

The smoke test job uses `--wait --wait-timeout 120` which relies on Docker Compose health checks. If the API takes longer than 30s to start (healthcheck `start_period`), the curl retry loop provides a secondary safety net. If CI runners are slow, increase `--wait-timeout` to 180.

### 10.6 Lazy Import Named Exports

The page components use named exports (e.g., `export const ScansPage = ...`). `React.lazy()` expects a default export, so the `.then((m) => ({ default: m.ScansPage }))` pattern is required. If a page component ever changes to a default export, update the lazy wrapper accordingly.

### 10.7 pip-audit vs pip audit

Use `pip-audit` (the standalone PyPI package) rather than `pip audit` (which does not exist as a pip subcommand). The CI job installs `pip-audit` explicitly.

### 10.8 Audit Job Non-Blocking

Both `pip-audit` and `pnpm audit` are configured to emit `::warning::` annotations rather than failing the pipeline. This is intentional — upstream CVEs in transitive dependencies should not block unrelated PRs. Once the dependency tree is clean, switch to hard failure by removing the `|| echo "::warning::..."` fallback.

### 10.9 Branch Coverage Gaps

`branch = true` in the coverage config will surface untested `if/else` paths that line coverage would miss. This may initially show lower coverage than expected. Common gaps:
- Error handling branches in `services/scanning.py` (e.g., `ConnectorNotConfiguredError`)
- Import fallback blocks in `services/worker.py` (e.g., `except ImportError`)
- These can be marked `# pragma: no cover` if they are genuinely untestable defensive code.

### 10.10 Multi-Module POM Detection

The `multi-module-monorepo` fixture's parent `pom.xml` must use `<packaging>pom</packaging>` for the pipeline to detect it as a multi-module project. Each child POM must reference the parent via `<parent>` block with matching `groupId` and `artifactId`.
