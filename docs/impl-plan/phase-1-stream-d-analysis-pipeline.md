# Phase 1 – Stream D: Analysis Pipeline + Golden Tests

**Authoritative reference**: `docs/development-plan.md` Sections 3, 7.4, 7.5, 11, 12  
**Single implementation file**: `apps/api/src/archlens/services/analysis/pipeline.py`  
**Test directory**: `apps/api/tests/golden/`  
**Fixture directory**: `testdata/golden-repos/`

---

## Table of Contents

1. [Pre-implementation Model Errata](#1-pre-implementation-model-errata)
2. [Data Types and Internal Contracts](#2-data-types-and-internal-contracts)
3. [Public Entrypoint: `analyze_repo`](#3-public-entrypoint-analyze_repo)
4. [Private Helper Specifications](#4-private-helper-specifications)
   - 4.1 `_classify_repo`
   - 4.2 `_detect_modules`
   - 4.3 `_extract_code_dependencies`
   - 4.4 `_scrub_secrets`
   - 4.5 `_parse_config_files`
   - 4.6 `_detect_cloud_resources`
   - 4.7 `_merge_evidence`
   - 4.8 `_apply_confidence_rules`
   - 4.9 `_persist_graph_results`
   - 4.10 `_apply_optional_ai_summary`
5. [Detection Algorithms Reference](#5-detection-algorithms-reference)
6. [Service Name Normalization](#6-service-name-normalization)
7. [Evidence Merging and Confidence Calculation](#7-evidence-merging-and-confidence-calculation)
8. [Secret Scrubbing Integration](#8-secret-scrubbing-integration)
9. [Golden Test Fixtures](#9-golden-test-fixtures)
   - 9.1 `single-service-feign`
   - 9.2 `resttemplate-config-url`
   - 9.3 `webclient-external`
   - 9.4 `datasource-postgres`
   - 9.5 `kafka-producer-consumer`
   - 9.6 `multi-module-monorepo`
   - 9.7 `ambiguous-low-confidence`
   - 9.8 `secrets-in-config`
   - 9.9 `cloud-resource-stub`
10. [Error Handling Strategy](#10-error-handling-strategy)
11. [Testing Strategy](#11-testing-strategy)
12. [Implementation Checklist](#12-implementation-checklist)

---

## 1. Pre-implementation Model Errata

Before writing `pipeline.py`, two mismatches between `db/models.py` and the canonical DDL in `development-plan.md` Section 3 **must** be resolved in an Alembic migration. The pipeline depends on the canonical schema.

### 1.1 Edge.type constraint

| Location | Values |
|---|---|
| `models.py` (current) | `calls`, `publishes`, `subscribes`, `connects`, `depends_on` |
| Canonical DDL | `CONTAINS`, `CALLS`, `USES_DB`, `PUBLISHES_TO`, `CONSUMES_FROM`, `USES_CLOUD_RESOURCE` |

Action: Update `Edge.__table_args__` type_check constraint and generate Alembic migration.

### 1.2 Edge.status constraint

| Location | Values |
|---|---|
| `models.py` (current) | `active`, `removed`, `suspected` |
| Canonical DDL | `discovered`, `confirmed`, `rejected` |

Action: Update constraint in models.py and generate Alembic migration.

### 1.3 Node.type constraint (missing `CloudResource`)

The `nodes` table DDL should include `CloudResource` as a valid type. Check `models.py`
`Node` model and add it if absent.

### 1.4 NodeAlias.source constraint

Canonical DDL permits: `canonical`, `config`, `repo`, `module`, `match-rule`, `manual`.  
Verify `models.py` matches; update if not.

> **These errata are prerequisites for Stream D. Assign to a micro-task before writing pipeline.py.**

---

## 2. Data Types and Internal Contracts

All internal types live at the top of `pipeline.py`. Use `TypedDict` for JSON-serialisable data
and `dataclass` for richer behavioural types.

```python
# apps/api/src/archlens/services/analysis/pipeline.py

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypedDict

logger = logging.getLogger(__name__)
```

### 2.1 `EvidenceItem` (TypedDict)

Matches the evidence object shape persisted in `edges.evidence` (JSONB array).

```python
class EvidenceItem(TypedDict):
    kind: Literal["config", "code", "filename", "manual"]
    file: str          # relative path within repo_path
    locator: str       # YAML key, annotation text, line:col, etc.
    detail: str        # human-readable explanation
    source_scan_id: str
    confidence: Literal["high", "medium", "low"]
```

### 2.2 `DetectedDependency` (dataclass)

Internal intermediate; never persisted directly.

```python
@dataclass
class DetectedDependency:
    source_service: str          # canonical service name (caller)
    target_name: str             # raw extracted name (callee / resource)
    edge_type: str               # CALLS | USES_DB | PUBLISHES_TO | CONSUMES_FROM | USES_CLOUD_RESOURCE
    evidence: list[EvidenceItem] = field(default_factory=list)
    # resolved after name normalization:
    target_node_type: str = "Service"  # Service | Database | Topic | ExternalSystem | CloudResource
    cloud_provider: str | None = None       # only for CloudResource nodes
    cloud_resource_type: str | None = None  # e.g. s3-bucket, lambda, api-gateway
    target_canonical_id: str = ""
```

### 2.3 `ModuleInfo` (dataclass)

```python
@dataclass
class ModuleInfo:
    path: Path           # absolute path to module root (contains pom.xml or build.gradle)
    name: str            # module artifact ID / directory name
    is_spring_boot: bool = False
    spring_app_name: str | None = None   # from spring.application.name
    canonical_service_name: str = ""     # set during normalization
```

### 2.4 `RepoClassification` (dataclass)

```python
@dataclass
class RepoClassification:
    framework: Literal["spring-boot", "generic-java", "unknown"]
    build_system: Literal["maven", "gradle", "unknown"]
    is_multi_module: bool = False
```

### 2.5 `RepoAnalysisContext` (dataclass)

Passed in from the caller (worker / scanning service). Contains everything the pipeline needs
that it cannot derive from the filesystem.

```python
@dataclass
class RepoAnalysisContext:
    project_key: str
    repo_slug: str
    repo_name: str
    branch: str | None = None
    # canonical repo node ID - caller constructs this
    repo_node_id: str = ""   # e.g. "repo:ARCH/orders-service"

    def __post_init__(self) -> None:
        if not self.repo_node_id:
            self.repo_node_id = f"repo:{self.project_key}/{self.repo_slug}"
```

### 2.6 `AnalysisResult` (dataclass)

Returned by `analyze_repo`. All lists use canonical IDs.

```python
@dataclass
class AnalysisResult:
    repo_node_id: str
    service_node_ids: list[str] = field(default_factory=list)
    all_node_ids: list[str] = field(default_factory=list)   # includes DB/Topic/Ext/Cloud
    edge_count: int = 0
    warnings: list[str] = field(default_factory=list)
    flagged_files: list[str] = field(default_factory=list)
    framework: str = "unknown"
    modules_found: int = 0
```

---

## 3. Public Entrypoint: `analyze_repo`

```python
async def analyze_repo(
    repo_path: Path,
    repo_info: RepoAnalysisContext,
    session: AsyncSession,
    scan_job_id: str,
) -> AnalysisResult:
```

### 3.1 Contract

| Parameter | Type | Description |
|---|---|---|
| `repo_path` | `Path` | Absolute path to the shallow-cloned repo on disk |
| `repo_info` | `RepoAnalysisContext` | Project key, slug, branch; caller provides |
| `session` | `AsyncSession` | SQLAlchemy async session; caller manages lifetime |
| `scan_job_id` | `str` | ID of the parent `ScanJob`; written to `evidence.source_scan_id` |

Returns `AnalysisResult`. Never raises; catches all internal exceptions, writes them to
warnings, and returns a partial result.

### 3.2 Algorithm

```
result = AnalysisResult(repo_node_id=repo_info.repo_node_id)

classification = _classify_repo(repo_path)
result.framework = classification.framework

modules = _detect_modules(repo_path, classification, repo_info)
result.modules_found = len(modules)

code_deps = _extract_code_dependencies(repo_path, modules)

flagged_files = _scrub_secrets(repo_path)
result.flagged_files = flagged_files
for f in flagged_files:
    result.warnings.append(f"Secret detected – skipped: {f}")

config_data = _parse_config_files(repo_path, flagged_files, modules)
config_deps = config_data["dependencies"]   # list[DetectedDependency]
# update module spring_app_name from config_data["app_names"]

cloud_deps = _detect_cloud_resources(repo_path, config_data, flagged_files)

all_deps = _merge_evidence(code_deps, config_deps, cloud_deps)
final_deps = _apply_confidence_rules(all_deps)

result = await _persist_graph_results(session, final_deps, repo_info, modules, scan_job_id, result)
result = _apply_optional_ai_summary(result, repo_info)

return result
```

### 3.3 Exception handling envelope

Each named step is wrapped individually:

```python
try:
    modules = _detect_modules(repo_path, classification, repo_info)
except Exception as exc:
    logger.warning("detect_modules failed: %s", exc)
    modules = []
    result.warnings.append(f"Module detection failed: {exc}")
```

The pipeline **never raises**. Partial data is always persisted.

---

## 4. Private Helper Specifications

### 4.1 `_classify_repo`

```python
def _classify_repo(repo_path: Path) -> RepoClassification:
```

**Purpose**: Determine framework and build system before any deeper scan.

**Algorithm**:

1. Check for `pom.xml` at root → build_system = `maven`
2. Check for `build.gradle` or `build.gradle.kts` at root → build_system = `gradle`
3. Search `**/*.java` files (limit first 20) for `@SpringBootApplication` annotation
4. Search root `pom.xml` for `<artifactId>spring-boot-starter` substring
5. Search root `build.gradle` for `id 'org.springframework.boot'` or `id("org.springframework.boot")`
6. If any Spring Boot signal found → framework = `spring-boot`; else if Java files exist → `generic-java`
7. Check for `<modules>` in root pom.xml or `include(` in `settings.gradle` → is_multi_module = True

**Files to scan**: root-level `pom.xml`, `build.gradle`, `build.gradle.kts`, `settings.gradle`,
`settings.gradle.kts`; first 20 `*.java` files found.

**Returns**: `RepoClassification`

**Edge cases**:
- Empty repo → `RepoClassification(framework="unknown", build_system="unknown")`
- Both pom.xml and build.gradle → prefer maven (pom.xml takes precedence)
- File read errors → log warning, continue

---

### 4.2 `_detect_modules`

```python
def _detect_modules(
    repo_path: Path,
    classification: RepoClassification,
    repo_info: RepoAnalysisContext,
) -> list[ModuleInfo]:
```

**Purpose**: Find every deployable unit (each Spring Boot module = one service node).

**Algorithm**:

**Maven single-module**:
- If root `pom.xml` exists and no `<modules>` tag → single ModuleInfo at `repo_path`
- Extract `<artifactId>` as module name

**Maven multi-module**:
- Parse root `pom.xml` for `<modules><module>...</module></modules>`
- For each declared module directory, look for `{module_dir}/pom.xml`
- A module is deployable if its pom.xml contains:
  - `spring-boot-maven-plugin` in `<build><plugins>` OR
  - `spring-boot-starter` in `<dependencies>`
- Non-deployable parent modules (packaging = `pom`) are skipped

**Gradle**:
- Parse `settings.gradle` for `include('module-name')` patterns (regex)
- Each included module with a `build.gradle` containing `apply plugin: 'org.springframework.boot'`
  or `id("org.springframework.boot")` is deployable

**For each deployable module**:
- Create `ModuleInfo(path=<abs_path>, name=<artifact_id_or_dir>, is_spring_boot=True)`
- `spring_app_name` is left `None` here; populated by `_parse_config_files`

**Returns**: `list[ModuleInfo]` (minimum 1 entry if anything Spring Boot-like is found)

**If no deployable module found**: return `[ModuleInfo(path=repo_path, name=repo_info.repo_slug, is_spring_boot=False)]` so the fallback module name comes from the actual repository context rather than the temporary clone directory name.

---

### 4.3 `_extract_code_dependencies`

```python
def _extract_code_dependencies(
    repo_path: Path,
    modules: list[ModuleInfo],
) -> list[DetectedDependency]:
```

**Purpose**: Extract service-to-service/resource dependencies from Java source files only.

**Files to scan**: `**/*.java` under each module's `src/main/java`

**Patterns** (all use `re.search` per file content):

#### Pattern A: `@FeignClient`

```python
FEIGN_PATTERN = re.compile(
    r'@FeignClient\s*\(\s*(?:name\s*=\s*|value\s*=\s*)?"([^"]+)"',
    re.IGNORECASE,
)
```

- Captures the service name string
- Edge type: `CALLS`
- Confidence: `high` (explicit annotation with literal name)
- Evidence kind: `code`
- Locator: `@FeignClient(name="<value>")`
- Detail: `Explicit Feign client target`

Also check for URL-based Feign (`url = "${...}"`) — if URL references a property placeholder,
set confidence to `medium`.

#### Pattern B: `RestTemplate` usage

**Step 1 – detect RestTemplate instantiation or injection in the class**:
```python
RESTTEMPLATE_USAGE = re.compile(r'\bRestTemplate\b')
```

**Step 2 – extract URL/host from the same file**:
```python
RESTTEMPLATE_URL_LITERAL = re.compile(
    r'restTemplate\.(?:get|post|put|delete|exchange|getForObject|postForObject)'
    r'\w*\s*\(\s*"(https?://[^"]+)"',
    re.IGNORECASE,
)
RESTTEMPLATE_URL_PROP = re.compile(
    r'@Value\s*\(\s*"\$\{([^}]+)\}"\s*\)',
)
```

- If literal URL found: confidence `medium` (code evidence, hardcoded URL)
  - If the URL hostname resembles an internal service name → attempt to extract target name
  - If the URL is clearly external (e.g. `api.external.com`) → node_type = `ExternalSystem`
- If `@Value` property reference found: confidence `medium` (code evidence, config-backed)
  - Record property key as locator; config parsing will attempt to resolve it
- Edge type: `CALLS`
- Evidence kind: `code`

#### Pattern C: `WebClient`

```python
WEBCLIENT_BASE_URL = re.compile(
    r'WebClient\.(?:builder\(\)\.baseUrl|create)\s*\(\s*"(https?://[^"]+)"',
    re.IGNORECASE,
)
WEBCLIENT_PROP = re.compile(
    r'WebClient\.builder\(\)\.baseUrl\s*\(\s*[^"]*\$\{([^}]+)\}',
)
```

- Literal external URL → `ExternalSystem` node, confidence `medium`
- Property reference → confidence `medium`, mark for config resolution
- Edge type: `CALLS`
- Evidence kind: `code`

#### Pattern D: `@KafkaListener`

```python
KAFKA_LISTENER = re.compile(
    r'@KafkaListener\s*\(\s*topics\s*=\s*\{?\s*"([^"]+)"',
    re.IGNORECASE,
)
KAFKA_LISTENER_PROP = re.compile(
    r'@KafkaListener\s*\(\s*topics\s*=\s*\{?\s*"\$\{([^}]+)\}"',
)
```

- Edge type: `CONSUMES_FROM`
- Confidence: `high` (explicit annotation with literal topic name)
- Confidence: `medium` (property reference)
- Evidence kind: `code`
- Target node type: `Topic`

#### Pattern E: `KafkaTemplate.send`

```python
KAFKA_SEND = re.compile(
    r'kafkaTemplate\.send\s*\(\s*"([^"]+)"',
    re.IGNORECASE,
)
KAFKA_SEND_PROP = re.compile(
    r'kafkaTemplate\.send\s*\(\s*[^"]*\$\{([^}]+)\}',
)
```

- Edge type: `PUBLISHES_TO`
- Confidence: `high` (literal), `medium` (property ref)
- Evidence kind: `code`
- Target node type: `Topic`

**Per-file processing**:

```python
for java_file in module_src.rglob("*.java"):
    try:
        content = java_file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.warning("Cannot read %s: %s", java_file, exc)
        continue
    rel = java_file.relative_to(repo_path)
    # apply all patterns above
```

**Returns**: `list[DetectedDependency]`

---

### 4.4 `_scrub_secrets`

```python
def _scrub_secrets(repo_path: Path) -> list[str]:
```

**Purpose**: Run `detect-secrets` over config and IaC files; return relative paths of flagged files.

**See Section 8 for the full detect-secrets integration spec.**

**Files targeted** (glob patterns, relative to `repo_path`):

```python
CONFIG_GLOBS = [
    "**/*.yml",
    "**/*.yaml",
    "**/*.properties",
    "**/*.env",
    "**/.env*",
    "**/template.yaml",
    "**/cloudformation*.yml",
    "**/*.tf",
]
```

**Returns**: `list[str]` of relative file paths that contain at least one secret finding.

---

### 4.5 `_parse_config_files`

```python
def _parse_config_files(
    repo_path: Path,
    flagged_files: list[str],
    modules: list[ModuleInfo],
) -> dict[str, Any]:
```

**Purpose**: Parse `application.yml` / `application.properties` for each module; extract service
names, dependency URLs, datasource configs, Kafka topic configs.

**Returns a dict** with keys:
- `"app_names"` – `dict[str, str]` mapping module.path str → `spring.application.name`
- `"dependencies"` – `list[DetectedDependency]`
- `"raw_config"` – `dict[str, Any]` raw flattened config per module path (for cloud detection)

**Config file search order** (per module):

1. `{module}/src/main/resources/application.yml`
2. `{module}/src/main/resources/application.yaml`
3. `{module}/src/main/resources/application.properties`
4. `{module}/src/main/resources/application-default.yml`

Skip any file whose relative path is in `flagged_files`.

**YAML parsing**:

```python
import yaml  # PyYAML is a transitive dep via detect-secrets

def _safe_load_yaml(path: Path) -> dict[str, Any] | None:
    try:
        with path.open(encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except yaml.YAMLError as exc:
        logger.warning("YAML parse error in %s: %s", path, exc)
        return None
    except OSError as exc:
        logger.warning("Cannot read %s: %s", path, exc)
        return None
```

**Properties parsing**:

```python
def _parse_properties(path: Path) -> dict[str, str]:
    result = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, _, v = line.partition("=")
                result[k.strip()] = v.strip()
    except OSError as exc:
        logger.warning("Cannot read %s: %s", path, exc)
    return result
```

**Extraction rules from YAML/properties**:

| Config key | Extracted value | Produces |
|---|---|---|
| `spring.application.name` | service name string | Updates `ModuleInfo.spring_app_name` |
| `spring.datasource.url` | JDBC URL string | `DetectedDependency` → `USES_DB`, type=`Database`, confidence=`high` |
| `spring.datasource.jdbc-url` | JDBC URL string | Same as above |
| `feign.client.config.<name>.url` | URL string | `DetectedDependency` → `CALLS`, confidence=`high` |
| `spring.cloud.openfeign.client.config.<name>.url` | URL string | Same as feign above |
| `spring.kafka.bootstrap-servers` | bootstrap string | Marks Kafka presence (used to validate Topic nodes) |
| `spring.kafka.consumer.topics` or any `topics:` list under kafka | topic names | `CONSUMES_FROM` evidence, confidence=`medium` |
| `spring.kafka.producer.topic` | topic name | `PUBLISHES_TO` evidence, confidence=`medium` |
| Custom URL properties matching `*.url` or `*.base-url` | URL string | `DetectedDependency` → `CALLS`, confidence=`medium` |

**JDBC URL parsing** (extract DB name):

```python
JDBC_URL_PATTERN = re.compile(
    r"jdbc:(\w+)://([^:/]+)(?::\d+)?/(\w+)",
)
# group(1) = driver type (postgresql, mysql, oracle, ...)
# group(2) = host
# group(3) = database name
```

Use group(3) as the DB node name; prepend `db:` for the canonical ID.

**URL → service name heuristic** (for `*.url` / `*.base-url` properties):

```python
def _url_to_service_name(url: str) -> tuple[str, str]:
    """Return (service_name, node_type) from a URL string."""
    # strip scheme
    host = re.sub(r'^https?://', '', url).split('/')[0].split(':')[0]
    # classify: if it looks like an internal hostname (no dots or *.internal)
    if '.' not in host or host.endswith('.internal') or host.endswith('.svc.cluster.local'):
        # likely internal service
        name = host.replace('.internal', '').replace('.svc.cluster.local', '')
        return name, "Service"
    else:
        # external
        return host, "ExternalSystem"
```

**Returns**: The `dict` described above.

---

### 4.6 `_detect_cloud_resources`

```python
def _detect_cloud_resources(
    repo_path: Path,
    config_data: dict[str, Any],
    flagged_files: list[str],
) -> list[DetectedDependency]:
```

**Purpose**: MVP stub. Identify AWS resource references that should become `CloudResource` nodes.

**Sources**:

**A. Config-based** (from `config_data["raw_config"]`):

```python
CLOUD_CONFIG_PATTERNS: list[tuple[re.Pattern, str, str]] = [
    # (pattern, provider, resource_type)
    (re.compile(r'arn:aws:s3:::([^\s"\']+)'), "aws", "s3-bucket"),
    (re.compile(r'arn:aws:lambda:[^:]+:[^:]+:function:([^\s"\']+)'), "aws", "lambda"),
    (re.compile(r'https://([a-z0-9]+)\.execute-api\.[^.]+\.amazonaws\.com'), "aws", "api-gateway"),
    (re.compile(r'([a-z0-9-]+)\.s3(?:[-.][\w-]+)?\.amazonaws\.com'), "aws", "s3-bucket"),
    (re.compile(r'([a-z0-9-]+)\.s3\.amazonaws\.com'), "aws", "s3-bucket"),
]
```

Scan all string values in `raw_config` (flatten nested dict recursively).

**B. Filename-based** (low-confidence placeholder):

```python
CLOUD_FILE_GLOBS = [
    "**/template.yaml",
    "**/template.yml",
    "**/cloudformation*.yml",
    "**/cloudformation*.yaml",
    "**/*.tf",
    "**/serverless.yml",
    "**/serverless.yaml",
]
```

If any of these files exist (and are not in `flagged_files`), produce a single low-confidence
`CloudResource` node with:
- `target_name = "<filename>-cloud-resources"`
- `cloud_provider = "generic"`
- `cloud_resource_type = "iac-stub"`
- confidence = `low`
- detail = `IaC file detected but not parsed (MVP stub)`

**Deduplication**: if the same ARN/bucket name appears multiple times, keep one
`DetectedDependency` with one `EvidenceItem` per occurrence (they differ by file/locator). Each emitted
cloud dependency must also populate `cloud_provider` and `cloud_resource_type` so node IDs can use the
canonical `cloud:<provider>:<resource-type>:<normalized-name>` format.

**DB/Topic preference**: if an ARN resource type matches a known database or messaging service
(e.g. RDS endpoint pattern, MSK, SQS/SNS), emit a `Database` or `Topic` node instead of
`CloudResource`. For MVP scope: only S3, Lambda, API Gateway → `CloudResource`. Everything else
→ skip with a logged note.

**Returns**: `list[DetectedDependency]`

---

### 4.7 `_merge_evidence`

```python
def _merge_evidence(
    code_deps: list[DetectedDependency],
    config_deps: list[DetectedDependency],
    cloud_deps: list[DetectedDependency],
) -> list[DetectedDependency]:
```

**Purpose**: Combine three dependency lists; merge evidence items for the same logical dependency.

**Merge key**: `(source_service, target_node_type, cloud_provider, cloud_resource_type, target_name, edge_type)` — all lowercased and normalised.

**Algorithm**:

```python
merged: dict[tuple[str, str, str, str, str, str], DetectedDependency] = {}
for dep in code_deps + config_deps + cloud_deps:
    key = (
        dep.source_service.lower(),
        dep.target_node_type,
        dep.cloud_provider or "",
        dep.cloud_resource_type or "",
        _normalize_name(dep.target_name),
        dep.edge_type,
    )
    if key in merged:
        merged[key].evidence.extend(dep.evidence)
    else:
        merged[key] = dep
return list(merged.values())
```

Where `_normalize_name` applies the alias normalization from Section 6.

**Target node type resolution**: when merging, the `target_node_type` from the highest-confidence
source takes precedence. Order: `Database` > `Topic` > `ExternalSystem` > `CloudResource` > `Service`.

---

### 4.8 `_apply_confidence_rules`

```python
def _apply_confidence_rules(
    deps: list[DetectedDependency],
) -> list[DetectedDependency]:
```

**Purpose**: Assign final edge confidence based on the aggregated evidence list.

**Rules** (deterministic, in priority order):

1. If **any** evidence item has `confidence == "high"` → edge confidence = `"high"`
2. Else if there are **≥ 2** evidence items all with `confidence == "medium"` → edge confidence = `"high"` (multiple agreeing medium → promote)
3. Else if there is **exactly 1** evidence item with `confidence == "medium"` → edge confidence = `"medium"`
4. Else → edge confidence = `"low"`

**Implementation**:

```python
def _apply_confidence_rules(deps: list[DetectedDependency]) -> list[DetectedDependency]:
    for dep in deps:
        confidences = [e["confidence"] for e in dep.evidence]
        if "high" in confidences:
            dep.final_confidence = "high"
        elif confidences.count("medium") >= 2:
            dep.final_confidence = "high"
        elif "medium" in confidences:
            dep.final_confidence = "medium"
        else:
            dep.final_confidence = "low"
    return deps
```

Add `final_confidence: str = "low"` field to `DetectedDependency`.

---

### 4.9 `_persist_graph_results`

```python
async def _persist_graph_results(
    session: AsyncSession,
    deps: list[DetectedDependency],
    repo_info: RepoAnalysisContext,
    modules: list[ModuleInfo],
    scan_job_id: str,
    result: AnalysisResult,
) -> AnalysisResult:
```

**Purpose**: Upsert all nodes and edges to PostgreSQL. Never persist raw secrets or source file
contents.

**Upsert strategy**: Use `INSERT ... ON CONFLICT DO UPDATE` via SQLAlchemy Core for atomicity.

**Step-by-step**:

1. **Upsert Repository node**:
   ```
   id = repo_info.repo_node_id  # e.g. "repo:ARCH/orders-service"
   type = "Repository"
   name = repo_info.repo_name
   ```

2. **For each module** (each Spring Boot module = one Service node):
   - Apply service name normalization (Section 6) to get `canonical_name`
   - `id = f"svc:{canonical_name}"`
   - Upsert node with `type="Service"`, `repo_id=repo_info.repo_node_id`
   - Upsert aliases (see Section 6)
   - Upsert `CONTAINS` edge: `(repo_node_id → svc_id, type="CONTAINS", confidence="high")`
     - Evidence: `{kind:"filename", file:"pom.xml", locator:"<artifactId>", detail:"Spring Boot module"}`

3. **For each `DetectedDependency`**:
   - Resolve `target_canonical_id` if not already set:
     - Apply `_make_node_id(dep.target_node_type, dep.target_name, provider=dep.cloud_provider, resource_type=dep.cloud_resource_type)`
   - Upsert target node (type from `dep.target_node_type`)
   - Upsert edge:
     - id = `f"edge:{dep.source_service}:{dep.target_name}:{dep.edge_type}".lower()`
     - upsert key: `(source_id, target_id, type)`
     - On conflict: append new evidence items to `evidence` JSONB array, update `last_seen_scan_id`
     - Never overwrite `status`, `curation_note`, `curated_by`, `curated_at` on re-scan

4. **Return updated `AnalysisResult`**.

**Node ID factory**:

```python
def _make_node_id(
    node_type: str,
    name: str,
    *,
    provider: str | None = None,
    resource_type: str | None = None,
) -> str:
    n = _normalize_name(name)
    match node_type:
        case "Service":
            return f"svc:{n}"
        case "Database":
            return f"db:{n}"
        case "Topic":
            return f"topic:{n}"
        case "ExternalSystem":
            return f"ext:{n}"
        case "CloudResource":
            provider_part = _normalize_name(provider or "generic")
            type_part = _normalize_name(resource_type or "resource")
            return f"cloud:{provider_part}:{type_part}:{n}"
        case _:
            return f"node:{n}"
```

**Evidence append SQL pattern** (PostgreSQL JSONB):
```sql
UPDATE edges
SET evidence = evidence || :new_evidence_jsonb,
    last_seen_scan_id = :scan_job_id,
    updated_at = NOW()
WHERE source_id = :src AND target_id = :tgt AND type = :etype
```

---

### 4.10 `_apply_optional_ai_summary`

```python
def _apply_optional_ai_summary(
    result: AnalysisResult,
    repo_info: RepoAnalysisContext,
) -> AnalysisResult:
```

**Purpose**: MVP stub. Returns `result` unchanged.

Future: calls GitHub Copilot / OpenAI API to generate a one-sentence service summary
and writes it to `nodes.metadata.summary`.

```python
def _apply_optional_ai_summary(result, repo_info):
    # MVP: stub — no external API calls
    return result
```

---

## 5. Detection Algorithms Reference

### 5.1 Summary table

| Pattern | Files | Regex / Parser | Target extraction | Confidence | Edge type |
|---|---|---|---|---|---|
| `@FeignClient(name=)` | `*.java` | regex | Annotation string value | high | CALLS |
| `@FeignClient(url=${})` | `*.java` | regex | Property key → config resolve | medium | CALLS |
| `RestTemplate` + literal URL | `*.java` | regex | URL hostname | medium | CALLS |
| `RestTemplate` + `@Value` | `*.java` | regex | Property key → config | medium | CALLS |
| `WebClient.create("url")` | `*.java` | regex | URL hostname | medium | CALLS |
| `WebClient.baseUrl(${})` | `*.java` | regex | Property key → config | medium | CALLS |
| `@KafkaListener(topics=)` | `*.java` | regex | Topic name literal | high | CONSUMES_FROM |
| `@KafkaListener(topics=${})` | `*.java` | regex | Property key | medium | CONSUMES_FROM |
| `kafkaTemplate.send("topic")` | `*.java` | regex | Topic name literal | high | PUBLISHES_TO |
| `kafkaTemplate.send(${})` | `*.java` | regex | Property key | medium | PUBLISHES_TO |
| `spring.datasource.url` | `*.yml` | PyYAML | JDBC URL → DB name | high | USES_DB |
| `feign.client.config.*.url` | `*.yml` | PyYAML | Service alias | high | CALLS |
| `*.url` / `*.base-url` custom | `*.yml` | PyYAML | URL heuristic | medium | CALLS |
| S3/Lambda ARN patterns | `*.yml` | regex over values | ARN resource name | medium | USES_CLOUD_RESOURCE |
| IaC filename detection | `*.tf`, `template.yaml` | glob | Filename stem | low | USES_CLOUD_RESOURCE |
| `@Value("${SVCNAME_URL}")` | `*.java` | regex | Env var name pattern | low | CALLS |

### 5.2 External URL classification

An HTTP URL is classified as `ExternalSystem` if:
- The hostname contains a public TLD (`.com`, `.io`, `.net`, `.org`, etc.)
- The hostname does **not** end with `.internal`, `.local`, `.svc.cluster.local`
- The hostname does **not** match a known-internal pattern from config

Otherwise, it is treated as a `Service` reference and the hostname is used as the service name.

---

## 6. Service Name Normalization

### 6.1 Canonical name derivation (priority order)

1. `spring.application.name` from `application.yml/properties` (preferred)
2. Maven `<artifactId>` from module `pom.xml`
3. Gradle project name from `settings.gradle`
4. Module directory name
5. Repo slug (last fallback)

All are lowercased.

### 6.2 Alias generation

Given a canonical name, generate the following aliases:

```python
def _generate_aliases(canonical: str) -> list[str]:
    aliases = set()
    aliases.add(canonical)
    # replace dots and underscores with hyphens
    normalized = canonical.replace("_", "-").replace(".", "-")
    aliases.add(normalized)
    # strip common suffixes
    for suffix in ("-service", "-api", "-svc", "-app"):
        if normalized.endswith(suffix):
            aliases.add(normalized[: -len(suffix)])
    # strip common prefixes
    for prefix in ("svc-", "service-"):
        if normalized.startswith(prefix):
            aliases.add(normalized[len(prefix):])
    return sorted(aliases)
```

### 6.3 Normalized alias (for DB uniqueness)

```python
def _normalize_name(name: str) -> str:
    """Produce a stable key for deduplication and DB storage."""
    return re.sub(r'[_.\s]+', '-', name.lower().strip())
```

### 6.4 Examples

| Input (spring.application.name) | canonical | aliases |
|---|---|---|
| `orders-service` | `orders-service` | `orders-service`, `orders` |
| `customer_api` | `customer_api` | `customer_api`, `customer-api`, `customer` |
| `PaymentService` | `paymentservice` | `paymentservice` |
| `svc-inventory` | `svc-inventory` | `svc-inventory`, `inventory` |

### 6.5 NodeAlias rows

For each service, insert aliases with:
- `source = "config"` if derived from `spring.application.name`
- `source = "module"` if derived from pom.xml artifactId / directory name
- `source = "match-rule"` for stripped suffix/prefix variants

---

## 7. Evidence Merging and Confidence Calculation

### 7.1 Merge key

Two `DetectedDependency` objects are the same logical dependency if all three match:
- `source_service` (after normalization)
- `target_name` (after normalization)
- `edge_type`

### 7.2 Evidence deduplication

Within a merged dependency, two `EvidenceItem` objects are deduplicated by `(kind, file, locator)`.
If they differ only in `source_scan_id`, keep both (distinct scan runs).

### 7.3 Confidence promotion examples

| Evidence items | Result |
|---|---|
| `[{confidence:"high"}]` | `high` |
| `[{confidence:"medium"}, {confidence:"medium"}]` | `high` (promoted) |
| `[{confidence:"medium"}]` | `medium` |
| `[{confidence:"low"}, {confidence:"low"}]` | `low` |
| `[{confidence:"low"}, {confidence:"medium"}]` | `medium` |
| `[{confidence:"low"}, {confidence:"high"}]` | `high` |
| `[{confidence:"medium"}, {confidence:"medium"}, {confidence:"low"}]` | `high` (2+ medium) |

### 7.4 Rescan behavior

On a subsequent scan of the same repo:
- Existing edges with `status = "confirmed"` or `status = "rejected"` are **not** downgraded
- New evidence is appended to the JSONB array
- `last_seen_scan_id` is updated
- `confidence` may be upgraded (high > medium > low) but never downgraded on re-scan

---

## 8. Secret Scrubbing Integration

### 8.1 detect-secrets Python API

```python
from detect_secrets import SecretsCollection
from detect_secrets.settings import default_settings

def _scrub_secrets(repo_path: Path) -> list[str]:
    """
    Run detect-secrets over config/IaC files.
    Returns relative paths of any file with at least one finding.
    """
    flagged: list[str] = []
    config_files = _collect_config_file_paths(repo_path)

    try:
        secrets = SecretsCollection()
        with default_settings():
            for abs_path in config_files:
                rel_path = str(abs_path.relative_to(repo_path))
                try:
                    secrets.scan_file(str(abs_path))
                except Exception as exc:
                    logger.warning("detect-secrets scan_file failed for %s: %s", rel_path, exc)
                    # conservative: treat as flagged
                    flagged.append(rel_path)
                    continue

        for filepath, findings in secrets:
            if findings:
                rel = str(Path(filepath).relative_to(repo_path))
                flagged.append(rel)
                logger.warning(
                    "Secret detected in %s (%d finding(s)) — file skipped",
                    rel,
                    len(findings),
                )
    except Exception as exc:
        # detect-secrets itself crashed — log, return empty (fail open: parse all files)
        logger.error("detect-secrets initialization failed: %s", exc)
        # Do NOT raise; continue with no flagged files
        return []

    return list(set(flagged))
```

### 8.2 `_collect_config_file_paths`

```python
def _collect_config_file_paths(repo_path: Path) -> list[Path]:
    globs = [
        "**/*.yml", "**/*.yaml", "**/*.properties",
        "**/.env", "**/.env.*", "**/template.yaml",
        "**/cloudformation*.yml", "**/*.tf",
    ]
    paths: list[Path] = []
    for pattern in globs:
        paths.extend(p for p in repo_path.glob(pattern) if p.is_file())
    # deduplicate
    return list({p.resolve(): p for p in paths}.values())
```

### 8.3 Warning record format

```python
# Added to scan_repo_status.warnings list:
f"Secret detected in {rel_path} — file excluded from config analysis"
```

### 8.4 Fail-open vs fail-closed

| Scenario | Behavior |
|---|---|
| `detect-secrets` library crashes entirely | Fail open: log error, scan no files flagged, continue |
| `scan_file()` raises for a single file | Fail closed for that file: mark it flagged, skip it, continue others |
| `detect-secrets` reports a finding | Skip that file; add warning; continue |
| File cannot be read (OSError) | Skip, log warning; do not flag as secret |

This is intentionally conservative: a `scan_file` crash treats the file as potentially secret
(fail closed per file), but a total library failure does not stop the scan.

---

## 9. Golden Test Fixtures

Each fixture consists of:
1. File tree to create under `testdata/golden-repos/{name}/`
2. Representative file contents
3. Expected `AnalysisResult`
4. `pytest` assertions

**Common test pattern**:

```python
# apps/api/tests/golden/test_golden_<name>.py

import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from archlens.services.analysis.pipeline import analyze_repo, RepoAnalysisContext

GOLDEN_ROOT = Path(__file__).parents[3] / "testdata" / "golden-repos"

@pytest.mark.asyncio
async def test_<name>():
    repo_path = GOLDEN_ROOT / "<name>"
    repo_info = RepoAnalysisContext(
        project_key="TEST",
        repo_slug="<name>",
        repo_name="<Name>",
    )
    session = AsyncMock()  # or use a real test DB session
    result = await analyze_repo(repo_path, repo_info, session, scan_job_id="scan-test-001")
    # assertions below
```

For DB-backed assertions (verifying actual upserts), use `pytest-asyncio` with a
`test_db_session` fixture from `apps/api/tests/conftest.py`.

---

### 9.1 `single-service-feign`

#### File tree

```
single-service-feign/
├── pom.xml
└── src/
    └── main/
        ├── java/com/example/order/
        │   ├── OrderApplication.java
        │   └── client/
        │       └── CustomerClient.java
        └── resources/
            └── application.yml
```

#### File contents

**`pom.xml`**:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 https://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.2.0</version>
    </parent>
    <groupId>com.example</groupId>
    <artifactId>order-service</artifactId>
    <version>0.0.1-SNAPSHOT</version>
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
    <build>
        <plugins>
            <plugin>
                <groupId>org.springframework.boot</groupId>
                <artifactId>spring-boot-maven-plugin</artifactId>
            </plugin>
        </plugins>
    </build>
</project>
```

**`application.yml`**:
```yaml
spring:
  application:
    name: order-service
```

**`OrderApplication.java`**:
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

**`CustomerClient.java`**:
```java
package com.example.order.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;

@FeignClient(name = "customer-service")
public interface CustomerClient {
    @GetMapping("/customers/{id}")
    Object getCustomer(@PathVariable String id);
}
```

#### Expected analysis

| Element | Value |
|---|---|
| Repository node | `repo:TEST/single-service-feign` |
| Service node | `svc:order-service` |
| Target node | `svc:customer-service` (type=Service) |
| Edge | `(svc:order-service → svc:customer-service, CALLS, confidence=high)` |
| Evidence | `{kind:"code", file:"src/main/java/.../CustomerClient.java", locator:"@FeignClient(name=\"customer-service\")", confidence:"high"}` |
| Warnings | `[]` |

#### Pytest assertions

```python
assert result.framework == "spring-boot"
assert result.modules_found == 1
assert "svc:order-service" in result.service_node_ids
assert result.warnings == []
assert result.edge_count == 2  # CONTAINS + CALLS
# DB assertions (using test_db_session):
edge = await get_edge(session, "svc:order-service", "svc:customer-service", "CALLS")
assert edge is not None
assert edge.confidence == "high"
assert len(edge.evidence) >= 1
assert edge.evidence[0]["kind"] == "code"
assert "customer-service" in edge.evidence[0]["locator"]
```

---

### 9.2 `resttemplate-config-url`

#### File tree

```
resttemplate-config-url/
├── pom.xml
└── src/
    └── main/
        ├── java/com/example/payment/
        │   ├── PaymentApplication.java
        │   └── service/
        │       └── InvoiceService.java
        └── resources/
            └── application.yml
```

#### File contents

**`pom.xml`**: Same structure as above but `<artifactId>payment-service</artifactId>`, no feign dep, adds `spring-boot-starter-web`.

**`application.yml`**:
```yaml
spring:
  application:
    name: payment-service

clients:
  invoice:
    base-url: http://invoice-service/api
```

**`InvoiceService.java`**:
```java
package com.example.payment.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;

@Service
public class InvoiceService {

    private final RestTemplate restTemplate;

    @Value("${clients.invoice.base-url}")
    private String invoiceBaseUrl;

    public InvoiceService(RestTemplate restTemplate) {
        this.restTemplate = restTemplate;
    }

    public Object getInvoice(String id) {
        return restTemplate.getForObject(invoiceBaseUrl + "/invoices/" + id, Object.class);
    }
}
```

#### Expected analysis

Two evidence sources for the same CALLS edge:
- Code evidence (medium): RestTemplate + `@Value("${clients.invoice.base-url}")`
- Config evidence (medium): `clients.invoice.base-url` = `http://invoice-service/api`

After merge: 2× medium → promoted to **high**.

| Element | Value |
|---|---|
| Service node | `svc:payment-service` |
| Target node | `svc:invoice-service` (hostname extracted from URL) |
| Edge | `CALLS, confidence=high` (promoted from 2× medium) |
| Evidence count | 2 (code + config) |

#### Pytest assertions

```python
assert result.framework == "spring-boot"
edge = await get_edge(session, "svc:payment-service", "svc:invoice-service", "CALLS")
assert edge.confidence == "high"
assert len(edge.evidence) == 2
kinds = {e["kind"] for e in edge.evidence}
assert "code" in kinds
assert "config" in kinds
```

---

### 9.3 `webclient-external`

#### File tree

```
webclient-external/
├── pom.xml
└── src/
    └── main/
        ├── java/com/example/notify/
        │   ├── NotifyApplication.java
        │   └── client/
        │       └── SlackClient.java
        └── resources/
            └── application.yml
```

#### File contents

**`application.yml`**:
```yaml
spring:
  application:
    name: notify-service
```

**`SlackClient.java`**:
```java
package com.example.notify.client;

import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.WebClient;

@Component
public class SlackClient {

    private final WebClient webClient = WebClient.create("https://hooks.slack.com/services");

    public void sendMessage(String message) {
        webClient.post()
                 .bodyValue(message)
                 .retrieve()
                 .toBodilessEntity()
                 .subscribe();
    }
}
```

#### Expected analysis

| Element | Value |
|---|---|
| Service node | `svc:notify-service` |
| Target node | `ext:hooks.slack.com` (type=ExternalSystem) |
| Edge | `CALLS, confidence=medium` |
| Evidence | `{kind:"code", file:"src/main/java/.../SlackClient.java", locator:"WebClient.create(\"https://hooks.slack.com/services\")", confidence:"medium"}` |

#### Pytest assertions

```python
edge = await get_edge(session, "svc:notify-service", "ext:hooks.slack.com", "CALLS")
assert edge is not None
assert edge.confidence == "medium"
target_node = await get_node(session, "ext:hooks.slack.com")
assert target_node.type == "ExternalSystem"
```

---

### 9.4 `datasource-postgres`

#### File tree

```
datasource-postgres/
├── pom.xml
└── src/
    └── main/
        ├── java/com/example/catalog/
        │   └── CatalogApplication.java
        └── resources/
            └── application.yml
```

#### File contents

**`application.yml`**:
```yaml
spring:
  application:
    name: catalog-service
  datasource:
    url: jdbc:postgresql://postgres:5432/catalog_db
    username: catalog_user
    password: ${DB_PASSWORD}
    driver-class-name: org.postgresql.Driver
  jpa:
    hibernate:
      ddl-auto: validate
```

Note: `password: ${DB_PASSWORD}` uses a placeholder — `detect-secrets` should not flag this.
The actual secret is not in the file.

#### Expected analysis

| Element | Value |
|---|---|
| Service node | `svc:catalog-service` |
| DB node | `db:catalog_db` (type=Database) |
| Edge | `(svc:catalog-service → db:catalog_db, USES_DB, confidence=high)` |
| Evidence | `{kind:"config", file:"src/main/resources/application.yml", locator:"spring.datasource.url", detail:"jdbc:postgresql://postgres:5432/catalog_db", confidence:"high"}` |

#### Pytest assertions

```python
assert result.framework == "spring-boot"
assert result.warnings == []
edge = await get_edge(session, "svc:catalog-service", "db:catalog_db", "USES_DB")
assert edge is not None
assert edge.confidence == "high"
db_node = await get_node(session, "db:catalog_db")
assert db_node.type == "Database"
```

---

### 9.5 `kafka-producer-consumer`

#### File tree

```
kafka-producer-consumer/
├── pom.xml
└── src/
    └── main/
        ├── java/com/example/order/
        │   ├── OrderApplication.java
        │   ├── producer/
        │   │   └── OrderProducer.java
        │   └── consumer/
        │       └── ShipmentConsumer.java
        └── resources/
            └── application.yml
```

#### File contents

**`application.yml`**:
```yaml
spring:
  application:
    name: order-service
  kafka:
    bootstrap-servers: kafka:9092
    producer:
      key-serializer: org.apache.kafka.common.serialization.StringSerializer
      value-serializer: org.springframework.kafka.support.serializer.JsonSerializer
    consumer:
      group-id: order-group
      auto-offset-reset: earliest
```

**`OrderProducer.java`**:
```java
package com.example.order.producer;

import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Service;

@Service
public class OrderProducer {

    private final KafkaTemplate<String, Object> kafkaTemplate;

    public OrderProducer(KafkaTemplate<String, Object> kafkaTemplate) {
        this.kafkaTemplate = kafkaTemplate;
    }

    public void publishOrder(Object order) {
        kafkaTemplate.send("orders-topic", order);
    }
}
```

**`ShipmentConsumer.java`**:
```java
package com.example.order.consumer;

import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

@Component
public class ShipmentConsumer {

    @KafkaListener(topics = "shipments-topic", groupId = "order-group")
    public void consume(Object message) {
        System.out.println("Received: " + message);
    }
}
```

#### Expected analysis

| Element | Value |
|---|---|
| Service node | `svc:order-service` |
| Topic node 1 | `topic:orders-topic` |
| Topic node 2 | `topic:shipments-topic` |
| Edge 1 | `(svc:order-service → topic:orders-topic, PUBLISHES_TO, confidence=high)` |
| Edge 2 | `(svc:order-service → topic:shipments-topic, CONSUMES_FROM, confidence=high)` |
| Evidence (edge 1) | `{kind:"code", locator:"kafkaTemplate.send(\"orders-topic\", ...)", confidence:"high"}` |
| Evidence (edge 2) | `{kind:"code", locator:"@KafkaListener(topics = \"shipments-topic\")", confidence:"high"}` |

#### Pytest assertions

```python
pub_edge = await get_edge(session, "svc:order-service", "topic:orders-topic", "PUBLISHES_TO")
assert pub_edge.confidence == "high"
con_edge = await get_edge(session, "svc:order-service", "topic:shipments-topic", "CONSUMES_FROM")
assert con_edge.confidence == "high"
```

---

### 9.6 `multi-module-monorepo`

#### File tree

```
multi-module-monorepo/
├── pom.xml                          ← parent POM
├── service-a/
│   ├── pom.xml
│   └── src/main/
│       ├── java/com/example/a/
│       │   └── ServiceAApplication.java
│       └── resources/
│           └── application.yml
└── service-b/
    ├── pom.xml
    └── src/main/
        ├── java/com/example/b/
        │   └── ServiceBApplication.java
        └── resources/
            └── application.yml
```

#### File contents

**Root `pom.xml`**:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<project>
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>monorepo-parent</artifactId>
    <version>1.0.0</version>
    <packaging>pom</packaging>
    <modules>
        <module>service-a</module>
        <module>service-b</module>
    </modules>
</project>
```

**`service-a/pom.xml`**:
```xml
<project>
    <parent>
        <groupId>com.example</groupId>
        <artifactId>monorepo-parent</artifactId>
        <version>1.0.0</version>
    </parent>
    <artifactId>service-a</artifactId>
    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
    </dependencies>
    <build>
        <plugins>
            <plugin>
                <groupId>org.springframework.boot</groupId>
                <artifactId>spring-boot-maven-plugin</artifactId>
            </plugin>
        </plugins>
    </build>
</project>
```

**`service-a/src/main/resources/application.yml`**:
```yaml
spring:
  application:
    name: service-a
```

**`service-b/pom.xml`**: Same structure, `<artifactId>service-b</artifactId>`.

**`service-b/src/main/resources/application.yml`**:
```yaml
spring:
  application:
    name: service-b
```

#### Expected analysis

| Element | Value |
|---|---|
| Repository node | `repo:TEST/multi-module-monorepo` |
| Service node A | `svc:service-a` |
| Service node B | `svc:service-b` |
| Edge 1 | `(repo:TEST/multi-module-monorepo → svc:service-a, CONTAINS, confidence=high)` |
| Edge 2 | `(repo:TEST/multi-module-monorepo → svc:service-b, CONTAINS, confidence=high)` |

#### Pytest assertions

```python
assert result.modules_found == 2
assert "svc:service-a" in result.service_node_ids
assert "svc:service-b" in result.service_node_ids
contains_a = await get_edge(session, result.repo_node_id, "svc:service-a", "CONTAINS")
assert contains_a is not None
contains_b = await get_edge(session, result.repo_node_id, "svc:service-b", "CONTAINS")
assert contains_b is not None
```

---

### 9.7 `ambiguous-low-confidence`

#### File tree

```
ambiguous-low-confidence/
├── pom.xml
└── src/
    └── main/
        ├── java/com/example/gateway/
        │   ├── GatewayApplication.java
        │   └── config/
        │       └── AppConfig.java
        └── resources/
            └── application.yml
```

#### File contents

**`application.yml`**:
```yaml
spring:
  application:
    name: gateway-service
# No explicit service URL; dependency discovered only via @Value env-var name pattern
```

**`AppConfig.java`**:
```java
package com.example.gateway.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;

@Configuration
public class AppConfig {

    // Only an environment variable reference — no URL, no explicit service name
    @Value("${PAYMENT_SERVICE_URL:}")
    private String paymentServiceUrl;
}
```

#### Expected analysis

The `@Value("${PAYMENT_SERVICE_URL:}")` pattern is detected.  
The env var name `PAYMENT_SERVICE_URL` → strip `_URL` suffix → `PAYMENT_SERVICE` → normalize → `payment-service`.  
This is an env-var-name-only hint with no URL value → confidence **low**.

| Element | Value |
|---|---|
| Service node | `svc:gateway-service` |
| Target node | `svc:payment-service` (inferred from env var name) |
| Edge | `CALLS, confidence=low` |
| Evidence | `{kind:"code", locator:"@Value(\"${PAYMENT_SERVICE_URL:}\")", confidence:"low"}` |

#### Env var name heuristic regex

```python
ENV_VAR_SERVICE_REF = re.compile(
    r'@Value\s*\(\s*"\$\{([A-Z][A-Z0-9_]+_(?:URL|HOST|BASE_URL|ENDPOINT))[^}]*\}"',
)
```

Strip `_URL`, `_HOST`, `_BASE_URL`, `_ENDPOINT` suffix; lowercase; replace `_` with `-`.

#### Pytest assertions

```python
edge = await get_edge(session, "svc:gateway-service", "svc:payment-service", "CALLS")
assert edge is not None
assert edge.confidence == "low"
assert edge.evidence[0]["kind"] == "code"
assert "PAYMENT_SERVICE_URL" in edge.evidence[0]["locator"]
```

---

### 9.8 `secrets-in-config`

#### File tree

```
secrets-in-config/
├── pom.xml
└── src/
    └── main/
        ├── java/com/example/billing/
        │   └── BillingApplication.java
        └── resources/
            └── application.yml
```

#### File contents

**`application.yml`**:
```yaml
spring:
  application:
    name: billing-service
  datasource:
    url: jdbc:postgresql://postgres:5432/billing_db
    username: billing_user
    # Intentionally hardcoded secret for golden test:
    password: Sup3rS3cr3tP@ssw0rd!
```

> **Important**: This file contains a realistic-looking hardcoded password.
> `detect-secrets` must detect it. The file is then skipped from config parsing.

#### Expected analysis

| Element | Value |
|---|---|
| Service node | `svc:billing-service` (detected from `@SpringBootApplication` in Java) |
| DB node | **absent** (application.yml was flagged and skipped) |
| Edge | **absent** (no parsed config, so no USES_DB evidence) |
| Warnings | `["Secret detected in src/main/resources/application.yml — file excluded from config analysis"]` |
| `flagged_files` | `["src/main/resources/application.yml"]` |

#### Pytest assertions

```python
assert "src/main/resources/application.yml" in result.flagged_files
assert len(result.warnings) >= 1
assert any("application.yml" in w for w in result.warnings)
# No database edge — config was skipped
db_edge = await get_edge(session, "svc:billing-service", "db:billing_db", "USES_DB")
assert db_edge is None
# Service node still created (from Java class detection)
svc_node = await get_node(session, "svc:billing-service")
assert svc_node is not None
```

---

### 9.9 `cloud-resource-stub`

#### File tree

```
cloud-resource-stub/
├── pom.xml
└── src/
    └── main/
        ├── java/com/example/storage/
        │   ├── StorageApplication.java
        │   └── service/
        │       └── S3StorageService.java
        └── resources/
            └── application.yml
```

#### File contents

**`application.yml`**:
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
```

**`S3StorageService.java`**:
```java
package com.example.storage.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class S3StorageService {

    @Value("${aws.s3.bucket-arn}")
    private String bucketArn;

    public void uploadFile(String key, byte[] data) {
        // S3 upload logic
    }
}
```

#### Expected analysis

| Element | Value |
|---|---|
| Service node | `svc:storage-service` |
| CloudResource node 1 | `cloud:aws:s3-bucket:my-app-uploads` |
| CloudResource node 2 | `cloud:aws:lambda:image-processor` |
| CloudResource node 3 | `cloud:aws:api-gateway:abc123xyz` |
| Edges | 3× `USES_CLOUD_RESOURCE` from `svc:storage-service` |
| Confidence | `medium` (config evidence with ARN pattern) |

#### Pytest assertions

```python
s3_edge = await get_edge(
    session, "svc:storage-service", "cloud:aws:s3-bucket:my-app-uploads", "USES_CLOUD_RESOURCE"
)
assert s3_edge is not None
assert s3_edge.confidence == "medium"
lambda_edge = await get_edge(
    session, "svc:storage-service", "cloud:aws:lambda:image-processor", "USES_CLOUD_RESOURCE"
)
assert lambda_edge is not None
cloud_node = await get_node(session, "cloud:aws:s3-bucket:my-app-uploads")
assert cloud_node.type == "CloudResource"
```

---

## 10. Error Handling Strategy

### 10.1 File-level errors

| Condition | Action |
|---|---|
| `OSError` reading any file | Log warning, skip file, continue |
| `yaml.YAMLError` parsing config | Log warning, skip file (treat as unparseable, not flagged-secret), continue |
| `xml.etree.ElementTree.ParseError` in pom.xml | Log warning, skip module, continue |
| `UnicodeDecodeError` in `.java` file | Re-open with `errors="replace"`, continue |

### 10.2 Module-level errors

| Condition | Action |
|---|---|
| No `pom.xml` or `build.gradle` found | Return single non-Spring-Boot module; repo still gets Repository node |
| Module found but no `@SpringBootApplication` or spring-boot plugin | `is_spring_boot=False`; include in result but don't create Service node unless fallback needed |
| Module has no `application.yml` | Service name falls back to artifactId/directory name; no dependency config extracted |

### 10.3 detect-secrets errors

See Section 8.4.

### 10.4 Persistence errors

| Condition | Action |
|---|---|
| `SQLAlchemyError` on upsert | Log error, add to `result.warnings`, skip this node/edge, continue |
| `IntegrityError` on duplicate key | Should not occur if upsert `ON CONFLICT` is used correctly; log as unexpected error |
| Session rolled back unexpectedly | `_persist_graph_results` wraps each node/edge individually; partial success is acceptable |

### 10.5 Total pipeline failure

The `analyze_repo` outer envelope catches all exceptions:

```python
try:
    # ... all steps ...
except Exception as exc:
    logger.exception("analyze_repo failed for %s: %s", repo_info.repo_node_id, exc)
    result.warnings.append(f"Pipeline error: {exc}")
return result
```

The caller (worker) is responsible for setting `scan_repo_status.status = "error"` if
`result.warnings` contains pipeline errors.

---

## 11. Testing Strategy

### 11.1 Unit tests (non-DB)

**Location**: `apps/api/tests/services/analysis/`

One test module per helper:

| File | Tests |
|---|---|
| `test_classify_repo.py` | spring-boot detected, generic java, unknown, maven vs gradle, multi-module flag |
| `test_detect_modules.py` | single module, multi-module Maven, Gradle, no-spring-boot module, parent POM skipped |
| `test_extract_code_dependencies.py` | each pattern (feign, RestTemplate, WebClient, Kafka), property ref vs literal, no false positives |
| `test_scrub_secrets.py` | flagged file returned, clean file not returned, detect-secrets crash handled |
| `test_parse_config_files.py` | datasource URL, feign client config, kafka topics, flagged file skipped, YAML parse error |
| `test_detect_cloud_resources.py` | S3 ARN, Lambda ARN, API Gateway URL, IaC filename stub, dedup |
| `test_merge_evidence.py` | same key merges evidence, different keys stay separate, type priority |
| `test_apply_confidence_rules.py` | all 7 examples from Section 7.3 |
| `test_service_normalization.py` | all 4 examples from Section 6.4, alias generation |

All unit tests use `tmp_path` (pytest fixture) to create minimal file structures and do **not**
require a database connection.

### 11.2 Golden tests (end-to-end with real files)

**Location**: `apps/api/tests/golden/`

One test file per golden repo:

| File | Golden repo | Key assertion |
|---|---|---|
| `test_single_service_feign.py` | `single-service-feign` | CALLS edge, high confidence, feign evidence |
| `test_resttemplate_config_url.py` | `resttemplate-config-url` | CALLS edge promoted to high, 2 evidence items |
| `test_webclient_external.py` | `webclient-external` | ExternalSystem node, CALLS medium |
| `test_datasource_postgres.py` | `datasource-postgres` | Database node, USES_DB high |
| `test_kafka_producer_consumer.py` | `kafka-producer-consumer` | PUBLISHES_TO + CONSUMES_FROM, both high |
| `test_multi_module_monorepo.py` | `multi-module-monorepo` | 2 service nodes, 2 CONTAINS edges |
| `test_ambiguous_low_confidence.py` | `ambiguous-low-confidence` | CALLS low, env-var evidence |
| `test_secrets_in_config.py` | `secrets-in-config` | flagged_files non-empty, no USES_DB edge |
| `test_cloud_resource_stub.py` | `cloud-resource-stub` | CloudResource nodes, USES_CLOUD_RESOURCE edges |

Golden tests may run against:
- A mock `AsyncSession` (for pure pipeline logic testing without DB)
- A real test database (for integration testing with actual upserts)

Mark DB-backed golden tests with `@pytest.mark.integration` to keep `pnpm api:test` fast.

### 11.3 Running tests

```bash
# Unit tests only (fast)
cd apps/api && pytest tests/services/ -v

# Golden tests (pipeline logic, mock DB)
cd apps/api && pytest tests/golden/ -v

# Integration golden tests (requires test DB)
cd apps/api && pytest tests/golden/ -m integration -v

# All analysis tests
cd apps/api && pytest tests/services/ tests/golden/ -v
```

---

## 12. Implementation Checklist

### Phase pre-requisites (before writing pipeline.py)

- [ ] Fix `Edge.type` constraint in `models.py` (errata 1.1)
- [ ] Fix `Edge.status` constraint in `models.py` (errata 1.2)
- [ ] Verify `Node.type` includes `CloudResource` (errata 1.3)
- [ ] Verify `NodeAlias.source` values match canonical DDL (errata 1.4)
- [ ] Generate and apply Alembic migration for above changes
- [ ] Create all 9 golden repo file trees under `testdata/golden-repos/`

### pipeline.py implementation order

- [ ] Define all TypedDicts and dataclasses (Section 2)
- [ ] Implement `_normalize_name` and `_generate_aliases` (Section 6)
- [ ] Implement `_classify_repo` (Section 4.1)
- [ ] Implement `_detect_modules` (Section 4.2)
- [ ] Implement `_scrub_secrets` (Section 8)
- [ ] Implement `_parse_config_files` (Section 4.5)
- [ ] Implement `_extract_code_dependencies` with all patterns (Section 4.3 + 5)
- [ ] Implement `_detect_cloud_resources` (Section 4.6)
- [ ] Implement `_merge_evidence` (Section 4.7)
- [ ] Implement `_apply_confidence_rules` (Section 4.8)
- [ ] Implement `_persist_graph_results` (Section 4.9)
- [ ] Implement `_apply_optional_ai_summary` stub (Section 4.10)
- [ ] Assemble `analyze_repo` (Section 3)

### Tests implementation order

- [ ] Unit tests for normalization (fast to write, validates core logic)
- [ ] Unit tests for `_classify_repo` + `_detect_modules`
- [ ] Create golden repo file trees
- [ ] Golden tests with mock session (validates pipeline without DB)
- [ ] Unit tests for confidence rules
- [ ] Unit tests for secret scrubbing (mock detect-secrets)
- [ ] Integration golden tests with test DB
