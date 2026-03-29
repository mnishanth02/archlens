# ArchLens — Finalized Implementation Plan

> Architecture discovery and dependency graph platform for enterprise cloud migration assessment.

---

## 1. Product Decisions (Confirmed)

| Decision | Answer |
|----------|--------|
| SCM Target | Bitbucket Data Center (self-hosted) |
| Repo Scale | 200-500 repos |
| Deployment | Internal tool, single-tenant, our own infra |
| Primary Users | Architects + engineering leads |
| MVP "Done" | Working internal demo with real repos |
| Team Size | 2-3 developers |
| Test Data | Real Bitbucket DC instance available |
| AI Policy | GitHub Copilot SDK is allowed |
| Manual Curation | Yes — confirm/reject edges from day one |
| Multi-SCM | Bitbucket first, abstract connector for future GitHub/GitLab/ADO |
| Code Sensitivity | Moderate — secret scrubbing required, no formal compliance |

---

## 2. Review Summary

The initial plan (`initial-plan.md`) was reviewed independently by three AI models — **GPT 5.4**, **Claude Opus 4.6**, and **Claude Sonnet 4.6**. All three agreed the original plan has strong domain understanding but was a product vision, not an implementation plan.

### Key Issues Identified (Consensus Across All Models)

| # | Issue | Resolution |
|---|-------|------------|
| 1 | Two conflicting data models defined in separate sections | Consolidated into one canonical model (Section 5) |
| 2 | MVP scope too broad (9+ capabilities) | Cut to essential features only (Section 9) |
| 3 | Neo4j premature for MVP (<1000 nodes) | Replaced with PostgreSQL (Section 10) |
| 4 | Security treated as future feature | Day-one security design added (Section 8) |
| 5 | Confidence scoring undefined despite being mentioned 5+ times | Defined as coarse bands: High/Medium/Low (Section 6) |
| 6 | AI integration vague — Copilot SDK isn't a knowledge extraction API | AI scoped to optional enrichment only (Section 11) |
| 7 | No scan lifecycle or error handling design | Full state machine defined (Section 7) |
| 8 | Bitbucket Cloud vs Data Center undecided | Bitbucket Data Center confirmed |
| 9 | No platform authentication model | Basic token auth for MVP, SSO in Phase 2 |
| 10 | No deployment architecture | Docker Compose target defined (Section 4) |
| 11 | Celery + Redis + Neo4j = too many infra components | Simplified to PostgreSQL only (Section 10) |
| 12 | Six separate analyzer components over-modularized | Single pipeline for MVP (Section 11) |
| 13 | tree-sitter premature for Spring Boot pattern matching | Regex/pattern matching for MVP (Section 11) |
| 14 | Monorepo detection missing from Phase 1 | Added basic multi-module Maven/Gradle detection |
| 15 | Migration output deferred to Phase 3 despite being the stated goal | Added AWS resource inventory to Phase 1 |
| 16 | No observability or monitoring | Structured logging + health endpoint added |
| 17 | No testing strategy | Golden test repos + integration tests recommended |
| 18 | No export capability in MVP | CSV/JSON export added to Phase 1 |
| 19 | Too many node/edge types on day one | Reduced to 5 node types + 5 edge types |
| 20 | No acceptance criteria for correctness | MVP success criteria defined (Section 14) |
| 21 | No clone lifecycle — storage, retention, cleanup | Shallow clone + ephemeral storage + auto-delete |
| 22 | No Bitbucket API rate limit handling | Exponential backoff + concurrency limits |

---

## 3. Product Overview

### What ArchLens Does

ArchLens connects to a Bitbucket Data Center instance, scans application and configuration repositories, identifies deployable services and their dependencies, and renders an explainable architecture graph. The graph shows service calls, databases, messaging systems, and external integrations — with confidence-scored, evidence-backed edges that architects can manually confirm or reject.

### Why It Exists

Enterprise organizations planning cloud migrations (e.g., AWS → Azure) need to understand their existing architecture before they can plan migration waves. Today, this knowledge lives in tribal knowledge, outdated wiki pages, and manual spreadsheets. ArchLens automates the discovery of this architecture from source code, configuration, and infrastructure-as-code.

### Who Uses It

- **Solution architects** — understanding system topology for migration planning
- **Engineering leads** — validating dependency assumptions, identifying coupling hotspots
- **Migration project managers** — (Phase 3+) generating migration wave plans and risk assessments

---

## 4. MVP Architecture

```
┌─────────────────┐     ┌──────────────────────┐     ┌──────────────────┐
│   React UI      │────▶│   FastAPI API         │────▶│   PostgreSQL     │
│   (graph        │     │   (REST endpoints)    │     │   (metadata +    │
│    explorer +   │     │                       │     │    graph model + │
│    scan mgmt)   │     │                       │     │    job queue)    │
└─────────────────┘     └──────────┬───────────┘     └──────────────────┘
                                   │
                        ┌──────────▼───────────┐
                        │   Background Worker   │
                        │   (asyncio + PG job   │
                        │    table polling)      │
                        └──────────┬───────────┘
                                   │
                        ┌──────────▼───────────┐
                        │   Analysis Pipeline   │
                        │   (per-repo,          │
                        │    single function)   │
                        └──────────────────────┘
```

### Design Principles

- **3 components only:** React frontend, FastAPI backend, PostgreSQL database
- **1 database:** PostgreSQL handles metadata, graph storage, and the job queue
- **1 deployment artifact:** Single `docker-compose.yml` — one command to start everything
- **No Neo4j** — PostgreSQL with `nodes` and `edges` tables + recursive CTEs handles <1000 nodes easily
- **No Celery/Redis** — asyncio background workers with a PostgreSQL job table is sufficient for 200-500 repos
- **No blob storage** — cloned repos are ephemeral and deleted after analysis

---

## 5. Canonical Data Model

This is the single source of truth. The original plan had three conflicting data models — this replaces all of them.

### Node Types (MVP — 5 types)

| Type | Description | Example |
|------|-------------|---------|
| `Repository` | A source repo in Bitbucket DC | `bitbucket.internal/PROJECT/orders-service` |
| `Service` | A deployable backend service | `orders-service`, `customer-api` |
| `Database` | Any data store | RDS PostgreSQL, Aurora, DynamoDB, Redis, Elasticsearch |
| `Topic` | Any messaging endpoint | Kafka topic, SQS queue, SNS topic |
| `ExternalSystem` | Third-party API or external dep | Stripe API, SendGrid, legacy mainframe |

### Edge Types (MVP — 5 types)

| Type | Description | Example |
|------|-------------|---------|
| `CONTAINS` | Repository contains Service(s) | `orders-repo` CONTAINS `orders-service` |
| `CALLS` | Service-to-service HTTP/gRPC call | `orders-service` CALLS `customer-service` |
| `USES_DB` | Service connects to a database | `orders-service` USES_DB `orders-postgres` |
| `PUBLISHES_TO` | Service publishes to a topic | `orders-service` PUBLISHES_TO `order-events` |
| `CONSUMES_FROM` | Service consumes from a topic | `billing-service` CONSUMES_FROM `order-events` |

### Database Schema

```sql
-- Nodes table
CREATE TABLE nodes (
    id          TEXT PRIMARY KEY,
    type        TEXT NOT NULL CHECK (type IN ('Repository', 'Service', 'Database', 'Topic', 'ExternalSystem')),
    name        TEXT NOT NULL,
    repo_id     TEXT REFERENCES nodes(id),
    metadata    JSONB DEFAULT '{}',
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    updated_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Edges table
CREATE TABLE edges (
    id              TEXT PRIMARY KEY,
    source_id       TEXT NOT NULL REFERENCES nodes(id),
    target_id       TEXT NOT NULL REFERENCES nodes(id),
    type            TEXT NOT NULL CHECK (type IN ('CONTAINS', 'CALLS', 'USES_DB', 'PUBLISHES_TO', 'CONSUMES_FROM')),
    confidence      TEXT NOT NULL CHECK (confidence IN ('high', 'medium', 'low')),
    evidence_type   TEXT NOT NULL CHECK (evidence_type IN ('config', 'code', 'iac', 'ai', 'manual')),
    evidence_detail JSONB DEFAULT '{}',
    status          TEXT NOT NULL DEFAULT 'discovered' CHECK (status IN ('discovered', 'confirmed', 'rejected')),
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Scan jobs table (replaces Celery)
CREATE TABLE scan_jobs (
    id          TEXT PRIMARY KEY,
    status      TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'partial')),
    total_repos INTEGER DEFAULT 0,
    scanned     INTEGER DEFAULT 0,
    failed      INTEGER DEFAULT 0,
    error_log   JSONB DEFAULT '[]',
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    updated_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Per-repo scan status within a job
CREATE TABLE scan_repo_status (
    id          TEXT PRIMARY KEY,
    scan_job_id TEXT NOT NULL REFERENCES scan_jobs(id),
    repo_id     TEXT NOT NULL,
    repo_name   TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    error_msg   TEXT,
    retries     INTEGER DEFAULT 0,
    started_at  TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);

-- Indexes
CREATE INDEX idx_nodes_type ON nodes(type);
CREATE INDEX idx_edges_source ON edges(source_id);
CREATE INDEX idx_edges_target ON edges(target_id);
CREATE INDEX idx_edges_status ON edges(status);
CREATE INDEX idx_scan_jobs_status ON scan_jobs(status);
CREATE INDEX idx_scan_repo_status_job ON scan_repo_status(scan_job_id);
```

**Expansion policy:** Add new node/edge types only when new analyzers produce data that doesn't fit the existing types. Each new type requires a schema migration and UI update.

---

## 6. Confidence Model

### Coarse Bands (MVP)

| Band | When Applied | Meaning | UI Treatment |
|------|-------------|---------|--------------|
| **High** | Deterministic config match (e.g., `application.yml` with explicit service URL), Feign client annotation with named target | Very likely correct | Solid line, green indicator |
| **Medium** | Code-level HTTP client usage (RestTemplate, WebClient) with inferred target, Spring Kafka annotation with topic name | Probably correct, review recommended | Dashed line, yellow indicator |
| **Low** | AI-inferred, environment variable hinting, indirect evidence only | Uncertain, needs manual confirmation | Dotted line, orange indicator |

### Combination Rules

When multiple evidence sources point to the same edge:
- If **any** source is High → edge is **High**
- If multiple Medium sources agree → promote to **High**
- If only Low sources → stays **Low**

### Future Evolution

Move to numeric scoring (0.0–1.0) only after:
1. At least 50 edges have been manually confirmed/rejected by users
2. Calibration data exists to train a scoring formula
3. Users have expressed a need for finer granularity

---

## 7. Scan Lifecycle

### State Machine

```
                ┌──────────┐
    User clicks │  QUEUED   │ Job created, repos enumerated
    "Start Scan"└─────┬────┘
                      ▼
                ┌──────────┐
    Worker picks│  RUNNING  │ Repos being analyzed one by one
    up job      └─────┬────┘
              ┌───────┼───────┐
              ▼       ▼       ▼
        ┌─────────┐ ┌──────┐ ┌─────────┐
        │SUCCEEDED│ │FAILED│ │ PARTIAL │
        │ All OK  │ │ All  │ │ Some OK │
        │         │ │failed│ │some fail│
        └─────────┘ └──────┘ └─────────┘
```

### Per-Repo Status

Each repository within a scan job has its own status:
- `queued` → waiting to be analyzed
- `running` → currently being cloned/analyzed
- `succeeded` → analysis complete, nodes/edges written
- `failed` → clone or analysis failed (error message stored)

### Retry Policy

- Failed repos retry up to **3 times** with exponential backoff
- After 3 failures, repo is marked `failed` with error details
- Users can re-trigger failed repos without rescanning successes (idempotent)

### UI Surface

- Scan dashboard shows: total repos, in progress, succeeded, failed
- Failed repos show error messages with "Retry" button
- Scan history shows past scans with timestamps and summary

---

## 8. Security Design

Security is a day-one concern, not a future feature. All three review models flagged this as critical.

### Secret Scrubbing

| Stage | Action |
|-------|--------|
| **During clone** | Shallow clone (`git clone --depth 1`) to minimize exposure |
| **Before analysis** | Run `detect-secrets` library on config files (YAML, properties, .env) |
| **During extraction** | Extract only relationship metadata — never store raw config values, connection strings, or credentials in the graph |
| **After analysis** | Auto-delete cloned repo directory immediately |

### Credential Management

| Credential | Storage | Access |
|------------|---------|--------|
| Bitbucket PAT | Encrypted in PostgreSQL or environment variable | Backend only, never exposed via API |
| Platform auth token | JWT with expiry | Frontend ↔ Backend |

### Data Protection

- Graph database stores relationship metadata only — no source code, no config values
- Cloned repos exist only in ephemeral temp directories during analysis
- Structured logging never includes credentials, tokens, or config values
- API responses never expose raw evidence file contents — only file paths and line numbers

### Platform Authentication (MVP)

- Simple token-based auth (API key or JWT)
- Single-tenant: one team, one instance
- Phase 2: SSO via Azure AD / Entra ID

---

## 9. MVP Feature Scope (Phase 1)

### ✅ In Scope

| Category | Features |
|----------|----------|
| **Bitbucket Integration** | PAT-based auth, project/repo listing, shallow clone, scheduled polling |
| **Repository Analysis** | Language/framework detection, multi-module Maven/Gradle detection |
| **Dependency Extraction** | Feign clients, RestTemplate, WebClient → `CALLS` edges |
| **Database Detection** | DataSource configs, ORM configs, JDBC URLs → `USES_DB` edges |
| **Messaging Detection** | Spring Kafka annotations, topic names → `PUBLISHES_TO` / `CONSUMES_FROM` |
| **Config Parsing** | `application.yml`, `application.properties`, `bootstrap.yml` |
| **Graph Storage** | PostgreSQL with nodes/edges tables, JSONB metadata |
| **Graph UI** | Search-and-drill-down explorer (NOT global mega-graph), node detail panel |
| **Confidence Display** | High/Medium/Low indicators on every edge |
| **Manual Curation** | Confirm/reject edges, user notes on edges |
| **Scan Management** | Start scan, view progress, see failures, retry failed repos |
| **Export** | CSV and JSON export of nodes and edges |
| **Migration Output** | AWS resource inventory linked to services |
| **Observability** | Structured logging, `/health` endpoint, scan metrics |
| **Deployment** | Docker Compose with PostgreSQL, FastAPI, React |

### ❌ Out of Scope (Phase 2+)

| Feature | Phase | Reason for Deferral |
|---------|-------|---------------------|
| Terraform/IaC parsing | Phase 2 | Adds complexity; config+code gets most value first |
| Node.js / Python analyzers | Phase 2 | Focus on Spring Boot first (enterprise standard) |
| React/Angular frontend flow mapping | Phase 2 | Requires different analysis approach |
| Request-flow tracing ("path from UI to DB") | Phase 2 | Overpromises — static analysis can't prove runtime flows |
| Environment comparison (dev/qa/prod) | Phase 3 | Requires per-environment scanning |
| Migration complexity scoring | Phase 3 | Needs a scoring model that doesn't exist yet |
| Azure target mapping suggestions | Phase 3 | Migration intelligence is Phase 3 |
| Migration wave planning | Phase 3 | Depends on risk scoring |
| Webhook-based repo sync | Phase 2 | Polling is simpler; webhooks need public endpoints |
| Multi-tenancy / RBAC | Phase 4 | Single-tenant internal tool for now |
| SSO / Azure AD | Phase 2 | Token auth sufficient for internal MVP |
| Portfolio dashboards | Phase 4 | Governance feature |
| Continuous sync | Phase 4 | Manual/scheduled scan is sufficient |
| tree-sitter deep analysis | Phase 2 | Regex is good enough for Spring Boot patterns |
| Neo4j graph database | Phase 4 | Only if PostgreSQL graph queries bottleneck |

---

## 10. Technical Stack

| Layer | Technology | Rationale |
|-------|-----------|-----------|
| **Backend API** | FastAPI (Python 3.11+) | Fast to build, excellent async support, OpenAPI docs auto-generated |
| **Background jobs** | `asyncio` + PostgreSQL job table | No Celery/Redis overhead; worker polls `scan_jobs` table |
| **Database** | PostgreSQL 15+ (single instance) | Metadata + graph model + job queue — one DB to deploy, backup, and operate |
| **Analysis engine** | Regex / pattern matching (Python `re`) | Fast to build, easy to debug, sufficient for Spring Boot patterns |
| **Frontend** | React 18 + react-force-graph | Lightweight graph rendering; upgrade to Cytoscape.js when graph sizes demand it |
| **AI enrichment** | GitHub Copilot SDK (optional) | Service role summarization only; toggle-off capable with zero impact on core |
| **Secret scanning** | `detect-secrets` (Python library) | Runs during ingestion pipeline; prevents credential leaks to graph DB |
| **Deployment** | Docker Compose | Single `docker-compose.yml` — PostgreSQL + FastAPI + React static build |
| **Testing** | pytest + golden test repos | Integration tests with synthetic repos that have known dependency graphs |

### Why Not These Technologies (For Now)

| Technology | Why Deferred |
|------------|-------------|
| **Neo4j** | Adds a separate DB to operate + Cypher learning curve. PostgreSQL handles <1000 nodes fine with recursive CTEs. Revisit in Phase 4 if traversal performance becomes an issue. |
| **Celery + Redis** | 2 additional infra components for a problem solvable with a PG job table. Add when >50 concurrent scan jobs exist. |
| **tree-sitter** | Full AST parsing is overkill for detecting Feign/RestTemplate patterns. Add in Phase 2 for multi-language support. |
| **Cytoscape.js** | Powerful but heavy bundle and steep learning curve. `react-force-graph` is sufficient for MVP graph sizes. |
| **Kubernetes** | Unnecessary for a single-tenant internal tool with 3 containers. Docker Compose is one command. |

---

## 11. Analysis Pipeline Design

### Single Pipeline (Not 6 Components)

The original plan proposed 6 separate analyzer components. For MVP targeting Spring Boot only, this is over-modularized. One `analyze_repo()` function runs these steps in sequence:

```
┌─────────────┐
│ 1. CLASSIFY  │  Detect language/framework from build files
│              │  (pom.xml, build.gradle, package.json)
└──────┬──────┘
       ▼
┌──────────────┐
│ 2. DETECT    │  Find multi-module Maven/Gradle projects
│    MODULES   │  (basic monorepo support for Phase 1)
└──────┬──────┘
       ▼
┌──────────────┐
│ 3. EXTRACT   │  Pattern match for dependencies:
│    DEPS      │  • Feign clients → CALLS
│              │  • RestTemplate/WebClient → CALLS
│              │  • DataSource/JDBC → USES_DB
│              │  • @KafkaListener / KafkaTemplate → PUBLISHES/CONSUMES
└──────┬──────┘
       ▼
┌──────────────┐
│ 4. PARSE     │  Extract targets from config:
│    CONFIGS   │  • application.yml / application.properties
│              │  • bootstrap.yml
│              │  • Service URLs, DB connection names, topic names
└──────┬──────┘
       ▼
┌──────────────┐
│ 5. MERGE     │  Combine code + config signals
│    EVIDENCE  │  Assign confidence band (High/Medium/Low)
│              │  Deduplicate edges
└──────┬──────┘
       ▼
┌──────────────┐
│ 6. AI ENRICH │  (OPTIONAL — toggle off with zero impact)
│              │  Copilot SDK: summarize service role
│              │  Attach summary as node metadata
└──────────────┘
```

### Detection Patterns (MVP — Spring Boot Focus)

| What | How | Confidence |
|------|-----|------------|
| **Feign clients** | Regex: `@FeignClient(name = "service-name")` or `@FeignClient(url = "...")` | High (explicit target) |
| **RestTemplate** | Regex: `restTemplate.getForObject("http://service-name/...")` | Medium (inferred target) |
| **WebClient** | Regex: `WebClient.builder().baseUrl("http://...")` | Medium (inferred target) |
| **DataSource** | Config: `spring.datasource.url=jdbc:postgresql://host/db` | High (explicit) |
| **Kafka producer** | Annotation: `@KafkaListener(topics = "topic-name")`, `KafkaTemplate.send("topic")` | High (explicit topic) |
| **Service URLs in config** | YAML/properties: keys ending in `.url`, `.uri`, `.base-url`, `.service-url` | High (config match) |
| **Spring Cloud discovery** | Config: `spring.application.name`, Eureka/Consul references | Medium (indirect) |

### Multi-Module Detection (Basic)

For Phase 1, detect multi-module projects via:
- Parent `pom.xml` with `<modules>` section
- Root `build.gradle` with `include` directives in `settings.gradle`
- Create separate `Service` nodes for each module that produces a deployable artifact

### Modularization Policy

Extract into separate analyzer modules only when:
1. A second language stack is added (Phase 2: Node.js/Python)
2. The single function exceeds ~500 lines
3. Testing individual steps independently becomes necessary

---

## 12. SCM Connector Abstraction

### Interface

```python
from abc import ABC, abstractmethod
from pathlib import Path
from dataclasses import dataclass

@dataclass
class Project:
    id: str
    name: str
    description: str | None

@dataclass
class Repo:
    id: str
    name: str
    project_id: str
    clone_url: str
    default_branch: str

class SCMConnector(ABC):
    @abstractmethod
    async def authenticate(self, credentials: dict) -> bool: ...

    @abstractmethod
    async def list_projects(self) -> list[Project]: ...

    @abstractmethod
    async def list_repos(self, project_id: str) -> list[Repo]: ...

    @abstractmethod
    async def clone_repo(self, repo: Repo, dest_path: Path, shallow: bool = True) -> Path: ...

    @abstractmethod
    async def get_file_content(self, repo: Repo, file_path: str) -> str | None: ...
```

### MVP Implementation: `BitbucketDCConnector`

- **Auth:** Personal Access Token (PAT) over HTTPS — simpler than OAuth for internal tool
- **API:** Bitbucket Data Center REST API (v1) — `/rest/api/1.0/projects`, `/rest/api/1.0/projects/{key}/repos`
- **Clone:** `git clone --depth 1 https://{pat}@bitbucket.internal/scm/{project}/{repo}.git`
- **Rate limiting:** Exponential backoff (1s → 2s → 4s → 8s), max 5 concurrent clones
- **Polling:** Manual trigger via UI + optional cron schedule; no webhooks for MVP

### Future Connectors (Phase 2+)

| Connector | When | Notes |
|-----------|------|-------|
| `GitHubConnector` | When GitHub repos need scanning | GitHub REST/GraphQL API |
| `GitLabConnector` | When GitLab repos need scanning | GitLab REST API |
| `AzureDevOpsConnector` | When ADO repos need scanning | Azure DevOps REST API |

---

## 13. UI Design Principles

### Search-and-Drill-Down (NOT Global Mega-Graph)

All three review models flagged that "interactive graph explorer" is underspecified and that large enterprise graphs become unreadable. The MVP UI should:

1. **Default view:** Search bar + recent scans — NOT a 500-node global graph
2. **Service-centric view:** Click a service → see its direct dependencies (1 hop)
3. **Expand on demand:** Click a neighbor → expand to see its dependencies
4. **Filter by:** confidence level, edge type, node type
5. **Edge details panel:** Click an edge → see confidence, evidence type, evidence location, confirm/reject buttons
6. **Scan dashboard:** Scan status, progress bar, failed repos with errors

### Key UI Components

| Component | Description |
|-----------|-------------|
| **Scan Manager** | Start new scan, view active/past scans, retry failures |
| **Graph Explorer** | Force-directed graph with zoom/pan, click-to-expand |
| **Node Detail Panel** | Service name, repo link, metadata, connected edges |
| **Edge Detail Panel** | Type, confidence, evidence file+line, confirm/reject buttons |
| **Search** | Search nodes by name, type, or repo |
| **Export** | Download CSV/JSON of current view or full graph |

### Graph Rendering

- **Library:** `react-force-graph` (lightweight, ~50KB, sufficient for <500 nodes)
- **Visual encoding:**
  - Node color = type (Service=blue, Database=green, Topic=purple, External=gray)
  - Edge style = confidence (solid=High, dashed=Medium, dotted=Low)
  - Edge color = status (discovered=gray, confirmed=green, rejected=red/hidden)
- **Performance:** Lazy-load nodes; never render full graph at once

---

## 14. MVP Success Criteria

| Metric | Target | How Measured |
|--------|--------|--------------|
| Service detection precision | >85% on pilot repos | Manual review of detected services vs. known services |
| Service-to-service edge precision | >80% on pilot repos | Manual review of detected edges vs. known dependencies |
| False positive rate | <20% of edges | Edges marked "rejected" by architects / total edges |
| Scan completion rate | >95% of repos scan successfully | `succeeded` repos / total repos per scan |
| Scan time (200 repos) | < 30 minutes | Wall clock from scan start to completion |
| Graph load time | < 3 seconds for 200-service graph | Browser performance measurement |
| User can confirm/reject edge | < 2 clicks | UX testing |

### Definition of "Done" for MVP

The MVP is done when:
1. A scan of the pilot Bitbucket DC project (real repos) completes successfully
2. The resulting graph accurately represents >80% of known service-to-service dependencies
3. An architect can navigate the graph, inspect edge evidence, and confirm/reject edges
4. The graph can be exported as CSV/JSON
5. The whole system runs from a single `docker-compose up` command

---

## 15. Phased Roadmap

### Phase 1 — Discovery MVP

**Goal:** Working internal demo with real repos  
**Team:** 2-3 developers  
**Scope:** Everything in "In Scope" (Section 9)  
**Validation:** >85% precision on service-to-service edges for pilot repos

### Phase 2 — Multi-Stack + Depth

**Goal:** Support for non-Spring-Boot services and deeper analysis  
**Scope:**
- Terraform/IaC parsing (AWS resource detection)
- Node.js analyzer (Express, NestJS patterns)
- Python analyzer (FastAPI, Flask, Django patterns)
- tree-sitter for deeper code analysis
- Monorepo deep segmentation
- SSO / Azure AD for platform auth
- Webhook-based repo sync
- Request-flow path exploration (static inference, NOT runtime tracing)

### Phase 3 — Migration Intelligence

**Goal:** Actionable migration planning outputs  
**Scope:**
- Azure target mapping suggestions (RDS → Azure DB, SQS → Azure Service Bus, etc.)
- Dependency risk scoring
- Migration wave planning (suggest service groups to migrate together)
- Architecture diff (current AWS vs. target Azure)
- Environment-aware scanning (dev/qa/prod comparisons)

### Phase 4 — Governance & Scale

**Goal:** Production-grade enterprise platform  
**Scope:**
- Continuous sync + approval workflows
- Advanced manual curation (beyond confirm/reject)
- Reports / export (PowerPoint, PDF)
- Portfolio-level dashboards
- Neo4j migration (only if PostgreSQL graph queries become a bottleneck)
- Multi-tenancy (only if product goes beyond internal use)
- RBAC and fine-grained access control

---

## 16. Risks & Mitigations

| # | Risk | Likelihood | Impact | Mitigation |
|---|------|-----------|--------|------------|
| 1 | **False positive dependencies** | High | Medium | Confidence bands + manual confirm/reject + evidence display |
| 2 | **Config spread across many locations** | High | Medium | Start with `application.yml` only; expand sources incrementally |
| 3 | **Multi-module project misdetection** | Medium | High | Basic pom.xml/build.gradle module detection in Phase 1 |
| 4 | **Bitbucket API rate limits** | Medium | Medium | Exponential backoff + max 5 concurrent clones + quota logging |
| 5 | **Large graph unreadable in UI** | Medium | Medium | Search-and-drill-down UX; never show global mega-graph |
| 6 | **Secrets in scanned repos** | High | High | detect-secrets scrubbing; ephemeral clones; no raw values in graph |
| 7 | **Dynamic/runtime behavior invisible** | High | Low (MVP) | Document limitation; future: import APM traces/logs |
| 8 | **Service naming inconsistency** | Medium | Medium | Use `spring.application.name` as canonical; allow manual rename |
| 9 | **Regex patterns miss edge cases** | Medium | Medium | Golden test repos catch regressions; add patterns as discovered |
| 10 | **Scope creep during MVP** | High | High | Strict in/out scope list (Section 9); defer everything else |

---

## 17. Testing Strategy

### Golden Test Repos

Create 3-5 synthetic Spring Boot repositories with known, documented dependency graphs:

| Repo | Contains | Expected Edges |
|------|----------|----------------|
| `test-orders-service` | Feign client to `customer-service`, Kafka producer to `order-events`, PostgreSQL datasource | 3 edges (CALLS, PUBLISHES_TO, USES_DB) |
| `test-customer-service` | RestTemplate to `notification-service`, PostgreSQL datasource | 2 edges (CALLS, USES_DB) |
| `test-notification-service` | Kafka consumer from `order-events`, external SMTP call | 2 edges (CONSUMES_FROM, CALLS) |
| `test-multi-module` | Parent pom with 3 modules, each a separate service | 3 CONTAINS edges + per-module deps |
| `test-monolith` | Single service with many DB connections | Multiple USES_DB edges |

### Test Levels

| Level | What | How |
|-------|------|-----|
| **Unit tests** | Individual regex patterns, config parsers | pytest with fixture files |
| **Integration tests** | Full `analyze_repo()` on golden repos | Assert expected nodes/edges in PostgreSQL |
| **API tests** | REST endpoints return correct data | pytest + httpx against FastAPI test client |
| **UI smoke tests** | Graph renders, search works, export downloads | Manual for MVP; Playwright later |

---

## 18. Observability (Day One)

| Concern | Implementation |
|---------|---------------|
| **Structured logging** | Python `structlog` with JSON output; log scan_id, repo_name, stage for every log line |
| **Health endpoint** | `GET /health` returns DB connectivity status + worker status |
| **Scan metrics** | Log: repos scanned, repos failed, analysis duration per repo, total scan duration |
| **Error tracking** | All analysis errors stored in `scan_repo_status.error_msg` and surfaced in UI |
| **Debugging** | Each edge stores `evidence_detail` JSONB with file path + line number — traceable back to source |

---

## 19. Recommended First Step

> **Run a 2-day spike:** Scan 3 real Spring Boot repos from your Bitbucket DC instance. Extract service dependencies from `application.yml` and Feign client annotations. Store nodes/edges in a PostgreSQL table. Render the graph in a browser with `react-force-graph`. If this works, the plan is validated. If it doesn't, the spike will reveal which assumptions were wrong — before you've invested weeks of development.

### Spike Success Criteria

- [ ] Successfully clone 3 repos from Bitbucket DC via PAT
- [ ] Detect at least 1 service-to-service dependency per repo
- [ ] Store nodes and edges in PostgreSQL
- [ ] Render a clickable graph in a React app
- [ ] Total spike duration: ≤ 2 days
