"""Analysis pipeline: scan a Java/Spring-Boot repository and persist a dependency graph."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypedDict

import yaml
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.logging import get_logger
from archlens.db.models import Edge, Node, NodeAlias

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Internal types
# ---------------------------------------------------------------------------


class EvidenceItem(TypedDict):
    kind: str  # "config" | "code" | "filename" | "manual"
    file: str | None
    locator: str | None
    detail: str
    source_scan_id: str | None
    confidence: str  # "high" | "medium" | "low"


@dataclass
class DetectedDependency:
    source_service: str
    target_name: str
    edge_type: str
    evidence: list[EvidenceItem] = field(default_factory=list)
    target_node_type: str = "Service"
    cloud_provider: str | None = None
    cloud_resource_type: str | None = None
    target_canonical_id: str = ""
    final_confidence: str = "low"


@dataclass
class ModuleInfo:
    path: Path
    name: str
    is_spring_boot: bool = False
    spring_app_name: str | None = None
    canonical_service_name: str = ""


@dataclass
class RepoClassification:
    framework: Literal["spring-boot", "generic-java", "unknown"]
    build_system: Literal["maven", "gradle", "unknown"]
    is_multi_module: bool = False


@dataclass
class RepoAnalysisContext:
    project_key: str
    repo_slug: str
    repo_name: str
    branch: str | None = None
    repo_node_id: str = ""

    def __post_init__(self) -> None:
        if not self.repo_node_id:
            self.repo_node_id = f"repo:{self.project_key}/{self.repo_slug}"


@dataclass
class AnalysisResult:
    repo_node_id: str
    service_node_ids: list[str] = field(default_factory=list)
    all_node_ids: list[str] = field(default_factory=list)
    edge_count: int = 0
    warnings: list[str] = field(default_factory=list)
    flagged_files: list[str] = field(default_factory=list)
    framework: str = "unknown"
    modules_found: int = 0


# ---------------------------------------------------------------------------
# Compiled regex patterns (module-level, for performance)
# ---------------------------------------------------------------------------

FEIGN_PATTERN = re.compile(
    r'@FeignClient\s*\(\s*(?:name\s*=\s*|value\s*=\s*)?"([^"]+)"',
    re.IGNORECASE,
)
FEIGN_URL_PROP = re.compile(
    r'@FeignClient\s*\([^)]*url\s*=\s*"\$\{([^}]+)\}"',
    re.IGNORECASE,
)

RESTTEMPLATE_USAGE = re.compile(r"\bRestTemplate\b")
RESTTEMPLATE_URL_LITERAL = re.compile(
    r"restTemplate\.(?:get|post|put|delete|exchange|getForObject"
    r"|postForObject|getForEntity|postForEntity)"
    r'\w*\s*\(\s*"(https?://[^"]+)"',
    re.IGNORECASE,
)
RESTTEMPLATE_URL_PROP = re.compile(
    r'@Value\s*\(\s*"\$\{([^}]+)\}"\s*\)',
    re.IGNORECASE,
)

WEBCLIENT_BASE_URL = re.compile(
    r'WebClient\.(?:builder\(\)\.baseUrl|create)\s*\(\s*"(https?://[^"]+)"',
    re.IGNORECASE,
)
WEBCLIENT_PROP = re.compile(
    r"WebClient\.builder\(\)\.baseUrl\s*\(\s*[^\"]*\$\{([^}]+)\}",
    re.IGNORECASE,
)

KAFKA_LISTENER = re.compile(
    r'@KafkaListener\s*\(\s*topics\s*=\s*\{?\s*"([^"]+)"',
    re.IGNORECASE,
)
KAFKA_LISTENER_PROP = re.compile(
    r'@KafkaListener\s*\(\s*topics\s*=\s*\{?\s*"\$\{([^}]+)\}"',
    re.IGNORECASE,
)
KAFKA_SEND = re.compile(
    r'kafkaTemplate\.send\s*\(\s*"([^"]+)"',
    re.IGNORECASE,
)
KAFKA_SEND_PROP = re.compile(
    r"kafkaTemplate\.send\s*\(\s*[^\"]*\$\{([^}]+)\}",
    re.IGNORECASE,
)

JDBC_URL_PATTERN = re.compile(
    r"jdbc:(\w+)://([^:/]+)(?::\d+)?/(\w+)",
)

CLOUD_CONFIG_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"arn:aws:s3:::([^\s\"']+)"), "aws", "s3-bucket"),
    (
        re.compile(r"arn:aws:lambda:[^:]+:[^:]+:function:([^\s\"']+)"),
        "aws",
        "lambda",
    ),
    (
        re.compile(
            r"https://([a-z0-9]+)\.execute-api\.[^.]+\.amazonaws\.com"
        ),
        "aws",
        "api-gateway",
    ),
    (
        re.compile(r"([a-z0-9-]+)\.s3(?:[-.][\w-]+)?\.amazonaws\.com"),
        "aws",
        "s3-bucket",
    ),
]

ENV_VAR_SERVICE_REF = re.compile(
    r'@Value\s*\(\s*"\$\{([A-Z][A-Z0-9_]+_(?:URL|HOST|BASE_URL|ENDPOINT))[^}]*\}"',
)

CONFIG_GLOBS = [
    "**/*.yml",
    "**/*.yaml",
    "**/*.properties",
    "**/.env",
    "**/.env.*",
    "**/template.yaml",
    "**/cloudformation*.yml",
    "**/*.tf",
]

CLOUD_FILE_GLOBS = [
    "**/template.yaml",
    "**/template.yml",
    "**/cloudformation*.yml",
    "**/cloudformation*.yaml",
    "**/*.tf",
    "**/serverless.yml",
    "**/serverless.yaml",
]


# ---------------------------------------------------------------------------
# Public entry-point
# ---------------------------------------------------------------------------


async def analyze_repo(
    repo_path: Path,
    repo_info: RepoAnalysisContext,
    session: AsyncSession,
    scan_job_id: str,
) -> AnalysisResult:
    """Analyse a repository and persist graph results.  Never raises."""
    result = AnalysisResult(repo_node_id=repo_info.repo_node_id)

    try:
        classification = _classify_repo(repo_path)
    except Exception as exc:
        logger.warning("classify_repo_failed", error=str(exc))
        classification = RepoClassification(
            framework="unknown", build_system="unknown"
        )
        result.warnings.append(f"Repo classification failed: {exc}")

    result.framework = classification.framework

    try:
        modules = _detect_modules(repo_path, classification, repo_info)
    except Exception as exc:
        logger.warning("detect_modules_failed", error=str(exc))
        modules = []
        result.warnings.append(f"Module detection failed: {exc}")

    result.modules_found = len(modules)

    try:
        code_deps = _extract_code_dependencies(repo_path, modules)
    except Exception as exc:
        logger.warning("extract_code_dependencies_failed", error=str(exc))
        code_deps = []
        result.warnings.append(f"Code dependency extraction failed: {exc}")

    try:
        flagged_files = _scrub_secrets(repo_path)
    except Exception as exc:
        logger.warning("scrub_secrets_failed", error=str(exc))
        flagged_files = []
        result.warnings.append(f"Secret scrubbing failed: {exc}")

    # If secret scanner returned no flags AND had no errors, that's
    # fine.  But if it failed completely (empty list after exception),
    # flag that config values may contain secrets.
    secrets_scanner_ok = not any(
        w.startswith("Secret scrubbing failed") for w in result.warnings
    )

    result.flagged_files = flagged_files
    for f in flagged_files:
        result.warnings.append(
            f"Secret detected in {f} — file excluded from config analysis"
        )

    try:
        config_data = _parse_config_files(repo_path, flagged_files, modules)
    except Exception as exc:
        logger.warning("parse_config_files_failed", error=str(exc))
        config_data: dict[str, Any] = {
            "app_names": {},
            "dependencies": [],
            "raw_config": {},
        }
        result.warnings.append(f"Config file parsing failed: {exc}")

    if not secrets_scanner_ok:
        result.warnings.append(
            "Secret scanner unavailable — config evidence may "
            "contain unredacted secrets"
        )

    config_deps: list[DetectedDependency] = config_data.get("dependencies", [])

    # Update module spring_app_name from config
    app_names: dict[str, str] = config_data.get("app_names", {})
    for module in modules:
        key = str(module.path)
        if key in app_names:
            module.spring_app_name = app_names[key]
        if module.spring_app_name:
            module.canonical_service_name = _normalize_name(
                module.spring_app_name
            )
        elif module.name:
            module.canonical_service_name = _normalize_name(module.name)
        else:
            module.canonical_service_name = _normalize_name(
                repo_info.repo_slug
            )

    try:
        cloud_deps = _detect_cloud_resources(
            repo_path, config_data, flagged_files
        )
    except Exception as exc:
        logger.warning("detect_cloud_resources_failed", error=str(exc))
        cloud_deps = []
        result.warnings.append(f"Cloud resource detection failed: {exc}")

    all_deps = _merge_evidence(code_deps, config_deps, cloud_deps)
    final_deps = _apply_confidence_rules(all_deps)

    try:
        result = await _persist_graph_results(
            session, final_deps, repo_info, modules, scan_job_id, result
        )
    except Exception as exc:
        logger.error("persist_graph_results_failed", error=str(exc))
        result.warnings.append(f"Persistence failed: {exc}")

    result = _apply_optional_ai_summary(result, repo_info)
    return result


# ---------------------------------------------------------------------------
# Repo classification
# ---------------------------------------------------------------------------


def _classify_repo(repo_path: Path) -> RepoClassification:
    build_system: Literal["maven", "gradle", "unknown"] = "unknown"
    framework: Literal["spring-boot", "generic-java", "unknown"] = "unknown"
    is_multi_module = False

    pom_path = repo_path / "pom.xml"
    gradle_path = repo_path / "build.gradle"
    gradle_kts_path = repo_path / "build.gradle.kts"

    if pom_path.exists():
        build_system = "maven"
    elif gradle_path.exists() or gradle_kts_path.exists():
        build_system = "gradle"

    spring_signals: list[bool] = []

    if pom_path.exists():
        try:
            content = pom_path.read_text(encoding="utf-8", errors="replace")
            if "spring-boot-starter" in content:
                spring_signals.append(True)
            if "<modules>" in content:
                is_multi_module = True
        except OSError as exc:
            logger.warning("cannot_read_pom", error=str(exc))

    for gradle_file in [gradle_path, gradle_kts_path]:
        if gradle_file.exists():
            try:
                content = gradle_file.read_text(
                    encoding="utf-8", errors="replace"
                )
                if "org.springframework.boot" in content:
                    spring_signals.append(True)
            except OSError as exc:
                logger.warning(
                    "cannot_read_gradle",
                    path=str(gradle_file),
                    error=str(exc),
                )

    for settings_file in [
        repo_path / "settings.gradle",
        repo_path / "settings.gradle.kts",
    ]:
        if settings_file.exists():
            try:
                content = settings_file.read_text(
                    encoding="utf-8", errors="replace"
                )
                if "include(" in content or "include '" in content:
                    is_multi_module = True
            except OSError as exc:
                logger.warning(
                    "cannot_read_settings_gradle", error=str(exc)
                )

    java_files = list(repo_path.rglob("*.java"))[:20]
    has_java = len(java_files) > 0
    for java_file in java_files:
        try:
            content = java_file.read_text(
                encoding="utf-8", errors="replace"
            )
            if "@SpringBootApplication" in content:
                spring_signals.append(True)
                break
        except OSError as exc:
            logger.warning(
                "cannot_read_java", path=str(java_file), error=str(exc)
            )

    if spring_signals:
        framework = "spring-boot"
    elif has_java:
        framework = "generic-java"

    return RepoClassification(
        framework=framework,
        build_system=build_system,
        is_multi_module=is_multi_module,
    )


# ---------------------------------------------------------------------------
# Module detection
# ---------------------------------------------------------------------------


def _detect_modules(
    repo_path: Path,
    classification: RepoClassification,
    repo_info: RepoAnalysisContext,
) -> list[ModuleInfo]:
    modules: list[ModuleInfo] = []

    if classification.build_system == "maven":
        modules = _detect_maven_modules(repo_path, repo_info)
    elif classification.build_system == "gradle":
        modules = _detect_gradle_modules(repo_path, repo_info)

    if not modules:
        modules = [
            ModuleInfo(
                path=repo_path,
                name=repo_info.repo_slug,
                is_spring_boot=False,
            )
        ]

    return modules


def _detect_maven_modules(
    repo_path: Path, repo_info: RepoAnalysisContext
) -> list[ModuleInfo]:
    pom_path = repo_path / "pom.xml"
    if not pom_path.exists():
        return []

    try:
        content = pom_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.warning("cannot_read_root_pom", error=str(exc))
        return []

    if "<modules>" in content:
        return _detect_maven_multi_modules(repo_path, content, repo_info)
    return _detect_maven_single_module(repo_path, content)


def _detect_maven_single_module(
    repo_path: Path, content: str
) -> list[ModuleInfo]:
    artifact_id = _extract_artifact_id(content) or repo_path.name
    is_spring_boot = (
        "spring-boot-starter" in content
        or "spring-boot-maven-plugin" in content
    )
    return [
        ModuleInfo(
            path=repo_path,
            name=artifact_id,
            is_spring_boot=is_spring_boot,
        )
    ]


def _detect_maven_multi_modules(
    repo_path: Path,
    parent_content: str,
    repo_info: RepoAnalysisContext,
) -> list[ModuleInfo]:
    modules: list[ModuleInfo] = []
    module_names = re.findall(r"<module>([^<]+)</module>", parent_content)
    for mod_name in module_names:
        mod_dir = repo_path / mod_name.strip()
        mod_pom = mod_dir / "pom.xml"
        if not mod_pom.exists():
            continue
        try:
            mod_content = mod_pom.read_text(
                encoding="utf-8", errors="replace"
            )
        except OSError as exc:
            logger.warning(
                "cannot_read_module_pom",
                module=mod_name,
                error=str(exc),
            )
            continue
        if "<packaging>pom</packaging>" in mod_content:
            continue
        artifact_id = _extract_artifact_id(mod_content) or mod_name.strip()
        is_spring_boot = (
            "spring-boot-starter" in mod_content
            or "spring-boot-maven-plugin" in mod_content
        )
        modules.append(
            ModuleInfo(
                path=mod_dir,
                name=artifact_id,
                is_spring_boot=is_spring_boot,
            )
        )
    return modules


def _detect_gradle_modules(
    repo_path: Path, repo_info: RepoAnalysisContext
) -> list[ModuleInfo]:
    settings_file = repo_path / "settings.gradle"
    settings_kts = repo_path / "settings.gradle.kts"
    modules: list[ModuleInfo] = []

    settings_content = None
    for sf in [settings_file, settings_kts]:
        if sf.exists():
            try:
                settings_content = sf.read_text(
                    encoding="utf-8", errors="replace"
                )
                break
            except OSError:
                pass

    if settings_content:
        # Match include('mod'), include("mod"), include 'mod', etc.
        included = re.findall(
            r"""include\s*\(?['":]([^'",:)]+)""", settings_content
        )
        for mod_name in included:
            mod_dir = repo_path / mod_name.strip().replace(":", "/")
            gradle_file = mod_dir / "build.gradle"
            if not gradle_file.exists():
                gradle_file = mod_dir / "build.gradle.kts"
            if not gradle_file.exists():
                continue
            try:
                content = gradle_file.read_text(
                    encoding="utf-8", errors="replace"
                )
            except OSError:
                continue
            is_spring_boot = "org.springframework.boot" in content
            modules.append(
                ModuleInfo(
                    path=mod_dir,
                    name=mod_name.strip(),
                    is_spring_boot=is_spring_boot,
                )
            )

    if not modules:
        for gradle_file in [
            repo_path / "build.gradle",
            repo_path / "build.gradle.kts",
        ]:
            if gradle_file.exists():
                try:
                    content = gradle_file.read_text(
                        encoding="utf-8", errors="replace"
                    )
                except OSError:
                    break
                is_spring_boot = "org.springframework.boot" in content
                modules.append(
                    ModuleInfo(
                        path=repo_path,
                        name=repo_info.repo_slug,
                        is_spring_boot=is_spring_boot,
                    )
                )
                break

    return modules


def _extract_artifact_id(pom_content: str) -> str | None:
    # Strip <parent>...</parent> blocks so we don't grab the parent's
    # artifactId (e.g. spring-boot-starter-parent).
    stripped = re.sub(
        r"<parent>.*?</parent>", "", pom_content, flags=re.DOTALL
    )
    match = re.search(r"<artifactId>([^<]+)</artifactId>", stripped)
    if match:
        return match.group(1).strip()
    return None


# ---------------------------------------------------------------------------
# Code dependency extraction
# ---------------------------------------------------------------------------


def _extract_code_dependencies(
    repo_path: Path,
    modules: list[ModuleInfo],
) -> list[DetectedDependency]:
    deps: list[DetectedDependency] = []

    for module in modules:
        source = module.canonical_service_name or _normalize_name(
            module.name
        )
        src_java = module.path / "src" / "main" / "java"
        if not src_java.exists():
            src_java = module.path

        for java_file in src_java.rglob("*.java"):
            try:
                content = java_file.read_text(
                    encoding="utf-8", errors="replace"
                )
            except OSError as exc:
                logger.warning(
                    "cannot_read_java",
                    path=str(java_file),
                    error=str(exc),
                )
                continue

            rel = str(java_file.relative_to(repo_path))

            _extract_feign_deps(content, rel, source, deps)
            _extract_resttemplate_deps(content, rel, source, deps)
            _extract_webclient_deps(content, rel, source, deps)
            _extract_kafka_deps(content, rel, source, deps)
            _extract_env_var_deps(content, rel, source, deps)

    return deps


def _extract_feign_deps(
    content: str,
    rel: str,
    source: str,
    deps: list[DetectedDependency],
) -> None:
    for match in FEIGN_PATTERN.finditer(content):
        target = match.group(1).strip()
        evidence: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": f'@FeignClient(name="{target}")',
            "detail": "Explicit Feign client target",
            "source_scan_id": None,
            "confidence": "high",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=target,
                edge_type="CALLS",
                evidence=[evidence],
                target_node_type="Service",
                final_confidence="high",
            )
        )

    for match in FEIGN_URL_PROP.finditer(content):
        prop_key = match.group(1).strip()
        evidence_url: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": f'@FeignClient(url="${{{prop_key}}}")',
            "detail": "Feign client with property URL reference",
            "source_scan_id": None,
            "confidence": "medium",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=prop_key,
                edge_type="CALLS",
                evidence=[evidence_url],
                target_node_type="Service",
                final_confidence="medium",
            )
        )


def _extract_resttemplate_deps(
    content: str,
    rel: str,
    source: str,
    deps: list[DetectedDependency],
) -> None:
    if not RESTTEMPLATE_USAGE.search(content):
        return

    for match in RESTTEMPLATE_URL_LITERAL.finditer(content):
        url = match.group(1).strip()
        svc_name, node_type = _url_to_service_name(url)
        evidence_rt: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": f'restTemplate.*(url="{url}")',
            "detail": f"RestTemplate HTTP call to {url}",
            "source_scan_id": None,
            "confidence": "medium",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=svc_name,
                edge_type="CALLS",
                evidence=[evidence_rt],
                target_node_type=node_type,
                final_confidence="medium",
            )
        )

    for match in RESTTEMPLATE_URL_PROP.finditer(content):
        prop_key = match.group(1).strip()
        evidence_prop: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": f'@Value("${{{prop_key}}}")',
            "detail": f"RestTemplate uses property ${{{prop_key}}}",
            "source_scan_id": None,
            "confidence": "medium",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=prop_key,
                edge_type="CALLS",
                evidence=[evidence_prop],
                target_node_type="Service",
                final_confidence="medium",
            )
        )


def _extract_webclient_deps(
    content: str,
    rel: str,
    source: str,
    deps: list[DetectedDependency],
) -> None:
    for match in WEBCLIENT_BASE_URL.finditer(content):
        url = match.group(1).strip()
        svc_name, node_type = _url_to_service_name(url)
        evidence_wc: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": f'WebClient.create("{url}")',
            "detail": f"WebClient HTTP call to {url}",
            "source_scan_id": None,
            "confidence": "medium",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=svc_name,
                edge_type="CALLS",
                evidence=[evidence_wc],
                target_node_type=node_type,
                final_confidence="medium",
            )
        )

    for match in WEBCLIENT_PROP.finditer(content):
        prop_key = match.group(1).strip()
        evidence_wcp: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": (
                f"WebClient.builder().baseUrl(${{{prop_key}}})"
            ),
            "detail": f"WebClient uses property ${{{prop_key}}}",
            "source_scan_id": None,
            "confidence": "medium",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=prop_key,
                edge_type="CALLS",
                evidence=[evidence_wcp],
                target_node_type="Service",
                final_confidence="medium",
            )
        )


def _extract_kafka_deps(
    content: str,
    rel: str,
    source: str,
    deps: list[DetectedDependency],
) -> None:
    for match in KAFKA_LISTENER.finditer(content):
        topic = match.group(1).strip()
        evidence_kl: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": f'@KafkaListener(topics = "{topic}")',
            "detail": f"Kafka consumer for topic {topic}",
            "source_scan_id": None,
            "confidence": "high",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=topic,
                edge_type="CONSUMES_FROM",
                evidence=[evidence_kl],
                target_node_type="Topic",
                final_confidence="high",
            )
        )

    for match in KAFKA_LISTENER_PROP.finditer(content):
        prop_key = match.group(1).strip()
        evidence_klp: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": (
                f'@KafkaListener(topics = "${{{prop_key}}}")'
            ),
            "detail": (
                f"Kafka consumer using property ${{{prop_key}}}"
            ),
            "source_scan_id": None,
            "confidence": "medium",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=prop_key,
                edge_type="CONSUMES_FROM",
                evidence=[evidence_klp],
                target_node_type="Topic",
                final_confidence="medium",
            )
        )

    for match in KAFKA_SEND.finditer(content):
        topic = match.group(1).strip()
        evidence_ks: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": f'kafkaTemplate.send("{topic}", ...)',
            "detail": (
                f"Kafka producer sending to topic {topic}"
            ),
            "source_scan_id": None,
            "confidence": "high",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=topic,
                edge_type="PUBLISHES_TO",
                evidence=[evidence_ks],
                target_node_type="Topic",
                final_confidence="high",
            )
        )

    for match in KAFKA_SEND_PROP.finditer(content):
        prop_key = match.group(1).strip()
        evidence_ksp: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": (
                f"kafkaTemplate.send(${{{prop_key}}}, ...)"
            ),
            "detail": (
                f"Kafka producer using property ${{{prop_key}}}"
            ),
            "source_scan_id": None,
            "confidence": "medium",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=prop_key,
                edge_type="PUBLISHES_TO",
                evidence=[evidence_ksp],
                target_node_type="Topic",
                final_confidence="medium",
            )
        )


def _extract_env_var_deps(
    content: str,
    rel: str,
    source: str,
    deps: list[DetectedDependency],
) -> None:
    for match in ENV_VAR_SERVICE_REF.finditer(content):
        env_var = match.group(1).strip()
        svc_name = env_var
        for suffix in ("_BASE_URL", "_ENDPOINT", "_HOST", "_URL"):
            if svc_name.endswith(suffix):
                svc_name = svc_name[: -len(suffix)]
                break
        svc_name = svc_name.lower().replace("_", "-")
        evidence_ev: EvidenceItem = {
            "kind": "code",
            "file": rel,
            "locator": f'@Value("${{{env_var}:}}")',
            "detail": (
                "Env var reference suggests service dependency: "
                f"{env_var}"
            ),
            "source_scan_id": None,
            "confidence": "low",
        }
        deps.append(
            DetectedDependency(
                source_service=source,
                target_name=svc_name,
                edge_type="CALLS",
                evidence=[evidence_ev],
                target_node_type="Service",
                final_confidence="low",
            )
        )


# ---------------------------------------------------------------------------
# Secret scrubbing
# ---------------------------------------------------------------------------


def _scrub_secrets(repo_path: Path) -> list[str]:
    """Run detect-secrets over config/IaC files.

    Returns relative paths of flagged files.
    """
    flagged: list[str] = []
    config_files = _collect_config_file_paths(repo_path)

    try:
        from detect_secrets import SecretsCollection
        from detect_secrets.settings import default_settings

        secrets = SecretsCollection()
        with default_settings():
            for abs_path in config_files:
                rel_path = str(abs_path.relative_to(repo_path))
                try:
                    secrets.scan_file(str(abs_path))
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "detect_secrets_scan_file_failed",
                        path=rel_path,
                        error=str(exc),
                    )
                    flagged.append(rel_path)
                    continue

        for filepath, findings in secrets:
            if findings:
                try:
                    rel = str(Path(filepath).relative_to(repo_path))
                except ValueError:
                    rel = filepath
                flagged.append(rel)
                logger.warning(
                    "secret_detected",
                    path=rel,
                    finding_count=len(findings),
                )
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "detect_secrets_initialization_failed", error=str(exc)
        )
        return []

    return list(set(flagged))


def _collect_config_file_paths(repo_path: Path) -> list[Path]:
    paths: list[Path] = []
    for pattern in CONFIG_GLOBS:
        paths.extend(p for p in repo_path.glob(pattern) if p.is_file())
    return list({p.resolve(): p for p in paths}.values())


# ---------------------------------------------------------------------------
# Config file parsing
# ---------------------------------------------------------------------------


def _parse_config_files(
    repo_path: Path,
    flagged_files: list[str],
    modules: list[ModuleInfo],
) -> dict[str, Any]:
    app_names: dict[str, str] = {}
    deps: list[DetectedDependency] = []
    raw_config: dict[str, Any] = {}

    for module in modules:
        config_files = [
            module.path / "src" / "main" / "resources" / "application.yml",
            module.path / "src" / "main" / "resources" / "application.yaml",
            module.path
            / "src"
            / "main"
            / "resources"
            / "application.properties",
            module.path
            / "src"
            / "main"
            / "resources"
            / "application-default.yml",
        ]

        source = module.canonical_service_name or _normalize_name(
            module.name
        )

        for config_path in config_files:
            if not config_path.exists():
                continue
            try:
                rel_path = str(config_path.relative_to(repo_path))
            except ValueError:
                rel_path = str(config_path)

            if rel_path in flagged_files:
                logger.info("config_file_skipped_flagged", path=rel_path)
                continue

            if config_path.suffix in (".yml", ".yaml"):
                parsed = _safe_load_yaml(config_path)
                if parsed is None:
                    continue
                flat = _flatten_dict(parsed)
            else:
                flat = _parse_properties(config_path)

            mod_key = str(module.path)
            raw_config[mod_key] = flat

            if "spring.application.name" in flat:
                app_names[mod_key] = str(flat["spring.application.name"])
                source = _normalize_name(
                    str(flat["spring.application.name"])
                )

            _extract_datasource_deps(flat, rel_path, source, deps)
            _extract_feign_config_deps(flat, rel_path, source, deps)
            _extract_custom_url_deps(flat, rel_path, source, deps)

            break  # Use first config file found per module

    return {
        "app_names": app_names,
        "dependencies": deps,
        "raw_config": raw_config,
    }


def _extract_datasource_deps(
    flat: dict[str, Any],
    rel_path: str,
    source: str,
    deps: list[DetectedDependency],
) -> None:
    for ds_key in ("spring.datasource.url", "spring.datasource.jdbc-url"):
        if ds_key in flat:
            jdbc_url = str(flat[ds_key])
            db_match = JDBC_URL_PATTERN.search(jdbc_url)
            if db_match:
                db_name = db_match.group(3)
                evidence: EvidenceItem = {
                    "kind": "config",
                    "file": rel_path,
                    "locator": ds_key,
                    "detail": jdbc_url,
                    "source_scan_id": None,
                    "confidence": "high",
                }
                deps.append(
                    DetectedDependency(
                        source_service=source,
                        target_name=db_name,
                        edge_type="USES_DB",
                        evidence=[evidence],
                        target_node_type="Database",
                        final_confidence="high",
                    )
                )


def _extract_feign_config_deps(
    flat: dict[str, Any],
    rel_path: str,
    source: str,
    deps: list[DetectedDependency],
) -> None:
    for key, val in flat.items():
        for prefix in (
            "feign.client.config.",
            "spring.cloud.openfeign.client.config.",
        ):
            if key.startswith(prefix) and key.endswith(".url"):
                middle = key[len(prefix) : -len(".url")]
                if "." not in middle:
                    svc_name, node_type = _url_to_service_name(str(val))
                    evidence_fc: EvidenceItem = {
                        "kind": "config",
                        "file": rel_path,
                        "locator": key,
                        "detail": str(val),
                        "source_scan_id": None,
                        "confidence": "high",
                    }
                    deps.append(
                        DetectedDependency(
                            source_service=source,
                            target_name=svc_name,
                            edge_type="CALLS",
                            evidence=[evidence_fc],
                            target_node_type=node_type,
                            final_confidence="high",
                        )
                    )


def _extract_custom_url_deps(
    flat: dict[str, Any],
    rel_path: str,
    source: str,
    deps: list[DetectedDependency],
) -> None:
    for key, val in flat.items():
        if not (key.endswith(".url") or key.endswith(".base-url")):
            continue
        if not isinstance(val, str):
            continue
        if key.startswith(("spring.", "feign.", "server.")):
            continue
        if val.startswith("http://") or val.startswith("https://"):
            svc_name, node_type = _url_to_service_name(val)
            evidence_cu: EvidenceItem = {
                "kind": "config",
                "file": rel_path,
                "locator": key,
                "detail": val,
                "source_scan_id": None,
                "confidence": "medium",
            }
            deps.append(
                DetectedDependency(
                    source_service=source,
                    target_name=svc_name,
                    edge_type="CALLS",
                    evidence=[evidence_cu],
                    target_node_type=node_type,
                    final_confidence="medium",
                )
            )


def _safe_load_yaml(path: Path) -> dict[str, Any] | None:
    try:
        with path.open(encoding="utf-8") as f:
            result = yaml.safe_load(f)
            return result if isinstance(result, dict) else {}
    except yaml.YAMLError as exc:
        logger.warning(
            "yaml_parse_error", path=str(path), error=str(exc)
        )
        return None
    except OSError as exc:
        logger.warning(
            "cannot_read_yaml", path=str(path), error=str(exc)
        )
        return None


def _parse_properties(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        for line in path.read_text(
            encoding="utf-8", errors="replace"
        ).splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, _, v = line.partition("=")
                result[k.strip()] = v.strip()
    except OSError as exc:
        logger.warning(
            "cannot_read_properties", path=str(path), error=str(exc)
        )
    return result


def _flatten_dict(
    d: dict[str, Any], prefix: str = ""
) -> dict[str, Any]:
    """Flatten a nested dict to dot-notation keys."""
    result: dict[str, Any] = {}
    for k, v in d.items():
        full_key = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict):
            result.update(_flatten_dict(v, full_key))
        else:
            result[full_key] = v
    return result


# ---------------------------------------------------------------------------
# Cloud resource detection
# ---------------------------------------------------------------------------


def _detect_cloud_resources(
    repo_path: Path,
    config_data: dict[str, Any],
    flagged_files: list[str],
) -> list[DetectedDependency]:
    deps: list[DetectedDependency] = []
    raw_config = config_data.get("raw_config", {})

    for mod_key, flat_config in raw_config.items():
        source = _normalize_name(Path(mod_key).name)
        app_names = config_data.get("app_names", {})
        if mod_key in app_names:
            source = _normalize_name(app_names[mod_key])

        for config_key, val in flat_config.items():
            if not isinstance(val, str):
                continue
            for pattern, provider, resource_type in CLOUD_CONFIG_PATTERNS:
                match = pattern.search(val)
                if match:
                    resource_name = match.group(1).strip()
                    evidence: EvidenceItem = {
                        "kind": "config",
                        "file": None,
                        "locator": f"{config_key}: {val}",
                        "detail": (
                            f"AWS {resource_type} reference: "
                            f"{resource_name}"
                        ),
                        "source_scan_id": None,
                        "confidence": "medium",
                    }
                    deps.append(
                        DetectedDependency(
                            source_service=source,
                            target_name=resource_name,
                            edge_type="USES_CLOUD_RESOURCE",
                            evidence=[evidence],
                            target_node_type="CloudResource",
                            cloud_provider=provider,
                            cloud_resource_type=resource_type,
                            final_confidence="medium",
                        )
                    )

    for glob_pattern in CLOUD_FILE_GLOBS:
        for iac_file in repo_path.glob(glob_pattern):
            if not iac_file.is_file():
                continue
            try:
                rel = str(iac_file.relative_to(repo_path))
            except ValueError:
                rel = str(iac_file)
            if rel in flagged_files:
                continue
            target_name = f"{iac_file.stem}-cloud-resources"
            evidence_iac: EvidenceItem = {
                "kind": "filename",
                "file": rel,
                "locator": rel,
                "detail": "IaC file detected but not parsed (MVP stub)",
                "source_scan_id": None,
                "confidence": "low",
            }
            source = _normalize_name(repo_path.name)
            deps.append(
                DetectedDependency(
                    source_service=source,
                    target_name=target_name,
                    edge_type="USES_CLOUD_RESOURCE",
                    evidence=[evidence_iac],
                    target_node_type="CloudResource",
                    cloud_provider="generic",
                    cloud_resource_type="iac-stub",
                    final_confidence="low",
                )
            )

    return deps


# ---------------------------------------------------------------------------
# Evidence merging & confidence
# ---------------------------------------------------------------------------


def _merge_evidence(
    code_deps: list[DetectedDependency],
    config_deps: list[DetectedDependency],
    cloud_deps: list[DetectedDependency],
) -> list[DetectedDependency]:
    merged: dict[
        tuple[str, str, str, str, str, str], DetectedDependency
    ] = {}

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
            existing = merged[key]
            existing_keys = {
                (e["kind"], e.get("file"), e.get("locator"))
                for e in existing.evidence
            }
            for ev in dep.evidence:
                ev_key = (ev["kind"], ev.get("file"), ev.get("locator"))
                if ev_key not in existing_keys:
                    existing.evidence.append(ev)
                    existing_keys.add(ev_key)
            type_priority = {
                "Database": 5,
                "Topic": 4,
                "ExternalSystem": 3,
                "CloudResource": 2,
                "Service": 1,
            }
            if type_priority.get(
                dep.target_node_type, 0
            ) > type_priority.get(existing.target_node_type, 0):
                existing.target_node_type = dep.target_node_type
        else:
            merged[key] = DetectedDependency(
                source_service=dep.source_service,
                target_name=dep.target_name,
                edge_type=dep.edge_type,
                evidence=list(dep.evidence),
                target_node_type=dep.target_node_type,
                cloud_provider=dep.cloud_provider,
                cloud_resource_type=dep.cloud_resource_type,
                target_canonical_id=dep.target_canonical_id,
                final_confidence=dep.final_confidence,
            )

    return list(merged.values())


def _apply_confidence_rules(
    deps: list[DetectedDependency],
) -> list[DetectedDependency]:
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


# ---------------------------------------------------------------------------
# Helpers: normalisation, aliases, IDs
# ---------------------------------------------------------------------------


def _normalize_name(name: str) -> str:
    """Produce a stable key for deduplication and DB storage."""
    return re.sub(r"[_.\s]+", "-", name.lower().strip())


def _generate_aliases(
    canonical: str,
) -> list[tuple[str, str]]:
    """Generate (alias, source) pairs for a service."""
    aliases: list[tuple[str, str]] = [(canonical, "canonical")]
    normalized = canonical.replace("_", "-").replace(".", "-")
    if normalized != canonical:
        aliases.append((normalized, "match-rule"))
    for suffix in ("-service", "-api", "-svc", "-app"):
        if normalized.endswith(suffix):
            stripped = normalized[: -len(suffix)]
            aliases.append((stripped, "match-rule"))
    for prefix in ("svc-", "service-"):
        if normalized.startswith(prefix):
            aliases.append((normalized[len(prefix) :], "match-rule"))
    return aliases


def _url_to_service_name(url: str) -> tuple[str, str]:
    """Return (service_name, node_type) from a URL string."""
    host = re.sub(r"^https?://", "", url).split("/")[0].split(":")[0]
    if (
        "." not in host
        or host.endswith(".internal")
        or host.endswith(".svc.cluster.local")
    ):
        name = host.replace(".internal", "").replace(
            ".svc.cluster.local", ""
        )
        return name, "Service"
    return host, "ExternalSystem"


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


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


async def _safe_execute(
    session: AsyncSession,
    stmt: Any,
) -> bool:
    """Execute a statement inside a savepoint so failures don't poison
    the outer transaction.  Returns True on success."""
    try:
        async with session.begin_nested():
            await session.execute(stmt)
        return True
    except SQLAlchemyError:
        # Savepoint was rolled back automatically
        raise


async def _persist_graph_results(
    session: AsyncSession,
    deps: list[DetectedDependency],
    repo_info: RepoAnalysisContext,
    modules: list[ModuleInfo],
    scan_job_id: str,
    result: AnalysisResult,
) -> AnalysisResult:
    edges_upserted = 0

    # 1. Upsert Repository node
    repo_node_id = repo_info.repo_node_id
    try:
        stmt = pg_insert(Node).values(
            id=repo_node_id,
            type="Repository",
            name=repo_info.repo_name,
            repo_id=None,
            metadata={},
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["id"],
            set_={"name": stmt.excluded.name},
        )
        await _safe_execute(session, stmt)
        if repo_node_id not in result.all_node_ids:
            result.all_node_ids.append(repo_node_id)
    except SQLAlchemyError as exc:
        logger.error("upsert_repo_node_failed", error=str(exc))
        result.warnings.append(f"Failed to upsert repo node: {exc}")

    # 2. For each module, upsert Service node + CONTAINS edge
    for module in modules:
        if not module.is_spring_boot and not module.canonical_service_name:
            continue

        canonical_name = module.canonical_service_name or _normalize_name(
            module.name
        )
        svc_id = f"svc:{canonical_name}"

        try:
            svc_stmt = pg_insert(Node).values(
                id=svc_id,
                type="Service",
                name=canonical_name,
                repo_id=repo_node_id,
                metadata={},
            )
            svc_stmt = svc_stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "name": svc_stmt.excluded.name,
                    "repo_id": svc_stmt.excluded.repo_id,
                },
            )
            await _safe_execute(session, svc_stmt)
            if svc_id not in result.service_node_ids:
                result.service_node_ids.append(svc_id)
            if svc_id not in result.all_node_ids:
                result.all_node_ids.append(svc_id)
        except SQLAlchemyError as exc:
            logger.error(
                "upsert_service_node_failed",
                service=canonical_name,
                error=str(exc),
            )
            result.warnings.append(
                f"Failed to upsert service node {canonical_name}: {exc}"
            )
            continue

        # Upsert aliases
        alias_source = "config" if module.spring_app_name else "module"
        for alias_val, alias_source_type in _generate_aliases(
            canonical_name
        ):
            normalized_alias = _normalize_name(alias_val)
            try:
                alias_stmt = pg_insert(NodeAlias).values(
                    node_id=svc_id,
                    alias=alias_val,
                    normalized_alias=normalized_alias,
                    source=(
                        alias_source
                        if alias_source_type == "canonical"
                        else alias_source_type
                    ),
                )
                alias_stmt = alias_stmt.on_conflict_do_nothing(
                    constraint="uq_node_aliases_node_id_normalized_alias"
                )
                await _safe_execute(session, alias_stmt)
            except SQLAlchemyError as exc:
                logger.warning(
                    "upsert_alias_failed",
                    alias=alias_val,
                    error=str(exc),
                )

        # Upsert CONTAINS edge
        contains_edge_id = (
            f"edge:{repo_node_id}->{svc_id}:CONTAINS"
        )
        contains_evidence: list[EvidenceItem] = [
            {
                "kind": "filename",
                "file": "pom.xml",
                "locator": (
                    f"<artifactId>{module.name}</artifactId>"
                ),
                "detail": "Spring Boot module detected",
                "source_scan_id": scan_job_id,
                "confidence": "high",
            }
        ]
        try:
            edge_stmt = pg_insert(Edge).values(
                id=contains_edge_id,
                source_id=repo_node_id,
                target_id=svc_id,
                type="CONTAINS",
                confidence="high",
                evidence=contains_evidence,
                status="discovered",
                first_seen_scan_id=scan_job_id,
                last_seen_scan_id=scan_job_id,
                metadata={},
            )
            edge_stmt = edge_stmt.on_conflict_do_update(
                constraint="uq_edges_source_target_type",
                set_={
                    "last_seen_scan_id": (
                        edge_stmt.excluded.last_seen_scan_id
                    ),
                    "evidence": text(
                        "edges.evidence || excluded.evidence"
                    ),
                },
            )
            await _safe_execute(session, edge_stmt)
            edges_upserted += 1
        except SQLAlchemyError as exc:
            logger.error(
                "upsert_contains_edge_failed",
                service=canonical_name,
                error=str(exc),
            )
            result.warnings.append(
                f"Failed to upsert CONTAINS edge for "
                f"{canonical_name}: {exc}"
            )

    # 3. For each dependency, upsert target node + edge
    for dep in deps:
        for ev in dep.evidence:
            ev["source_scan_id"] = scan_job_id

        source_id = f"svc:{_normalize_name(dep.source_service)}"
        target_id = _make_node_id(
            dep.target_node_type,
            dep.target_name,
            provider=dep.cloud_provider,
            resource_type=dep.cloud_resource_type,
        )
        dep.target_canonical_id = target_id

        try:
            target_stmt = pg_insert(Node).values(
                id=target_id,
                type=dep.target_node_type,
                name=dep.target_name,
                repo_id=None,
                metadata={},
            )
            target_stmt = target_stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={"name": target_stmt.excluded.name},
            )
            await _safe_execute(session, target_stmt)
            if target_id not in result.all_node_ids:
                result.all_node_ids.append(target_id)
        except SQLAlchemyError as exc:
            logger.error(
                "upsert_target_node_failed",
                target=target_id,
                error=str(exc),
            )
            result.warnings.append(
                f"Failed to upsert target node {target_id}: {exc}"
            )
            continue

        edge_id = (
            f"edge:{_normalize_name(dep.source_service)}"
            f":{_normalize_name(dep.target_name)}"
            f":{dep.edge_type}".lower()
        )
        try:
            edge_stmt = pg_insert(Edge).values(
                id=edge_id,
                source_id=source_id,
                target_id=target_id,
                type=dep.edge_type,
                confidence=dep.final_confidence,
                evidence=dep.evidence,
                status="discovered",
                first_seen_scan_id=scan_job_id,
                last_seen_scan_id=scan_job_id,
                metadata={},
            )
            edge_stmt = edge_stmt.on_conflict_do_update(
                constraint="uq_edges_source_target_type",
                set_={
                    "last_seen_scan_id": (
                        edge_stmt.excluded.last_seen_scan_id
                    ),
                    "evidence": text(
                        "edges.evidence || excluded.evidence"
                    ),
                },
            )
            await _safe_execute(session, edge_stmt)
            edges_upserted += 1
        except SQLAlchemyError as exc:
            logger.error(
                "upsert_edge_failed",
                edge_id=edge_id,
                error=str(exc),
            )
            result.warnings.append(
                f"Failed to upsert edge {edge_id}: {exc}"
            )

    result.edge_count = edges_upserted
    await session.commit()
    return result


# ---------------------------------------------------------------------------
# AI summary stub
# ---------------------------------------------------------------------------


def _apply_optional_ai_summary(
    result: AnalysisResult,
    repo_info: RepoAnalysisContext,
) -> AnalysisResult:
    # MVP stub — no external API calls
    return result
