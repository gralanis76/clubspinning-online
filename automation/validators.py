"""Validadores de sintaxis, imports stdlib-only, configuración, plantillas y secretos (stdlib-only)."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
import sys
import tomllib
from typing import Any
import xml.etree.ElementTree as ET

from automation import AutomationError
from automation.config_loader import (
    AppConfig,
    ConfigError,
    ENV_VAR_NAME_RE,
    SECRET_PATTERNS,
    is_placeholder_value,
    is_safe_identifier,
    load_config,
    parse_dotenv,
)
from automation.content_generator import (
    LEAKED_TOKEN_RE,
    STUB_RE,
    TOKEN_RE,
    TemplateRenderError,
    build_template_context,
    load_backlog,
    render_template_text,
)
from automation.kpi_reporter import MetricsError, compute_kpi_summary, load_metrics


FORBIDDEN_THIRD_PARTY_IMPORTS: frozenset[str] = frozenset(
    {
        "pyyaml",
        "yaml",
        "jsonschema",
        "ruff",
        "flake8",
        "dotenv",
        "python_dotenv",
        "requests",
        "httpx",
        "aiohttp",
        "pydantic",
        "jinja2",
    }
)

SKIP_SCAN_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "__pycache__",
        ".pytest_cache",
        "outbox",
        "out",
        "state",
        ".venv",
        "venv",
        "node_modules",
    }
)

TEXT_SCAN_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".json",
        ".toml",
        ".md",
        ".svg",
        ".txt",
        ".yml",
        ".yaml",
        ".ini",
        ".cfg",
        ".env",
        ".example",
        ".local",
        ".html",
    }
)

SENSITIVE_ASSIGN_RE = re.compile(
    r"""(?:^|[\s,{&?])(?:export[ \t]+)?['"]?([A-Z0-9_]*(?:PASSWORD|TOKEN|SECRET|API_KEY)|[A-Z0-9_]*_ENV|ENV_VAR)['"]?[ \t]*[:=][ \t]*(?:"((?:[^"\\\r\n]|\\.)*)"|'((?:[^'\\\r\n]|\\.)*)'|([^\s'",}&\]]+(?:[ \t]+[^\s'"#,}&\]]+)*))""",
    re.MULTILINE | re.IGNORECASE,
)

_LINE_UNQUOTED_ASSIGN_RE = re.compile(
    r"""^[ \t]*(?:export[ \t]+)?['"]?([A-Z0-9_]*(?:PASSWORD|TOKEN|SECRET|API_KEY)|[A-Z0-9_]*_ENV|ENV_VAR)['"]?[ \t]*[:=][ \t]*([^'"\s\r\n][^\r\n]*)$""",
    re.IGNORECASE,
)

_BENIGN_UNQUOTED_LITERALS: frozenset[str] = frozenset({"true", "false", "null", "none"})

_SENSITIVE_DOTENV_KEY_RE = re.compile(
    r"^[A-Z0-9_]*(?:PASSWORD|TOKEN|SECRET|API_KEY)$",
    re.IGNORECASE,
)

JSON_SENSITIVE_KV_RE = re.compile(
    r'"([^"\\\r\n]*(?:password|token|secret|api_key)[^"\\\r\n]*|[^"\\\r\n]*_env|env_var)"\s*:\s*"((?:[^"\\\r\n]|\\.)+)"',
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    details: str


@dataclass(frozen=True)
class ValidationReport:
    passed: bool
    checks: list[CheckResult]
    errors: list[str]
    warnings: list[str]


def check_python_syntax_and_stdlib(workspace_dir: Path) -> CheckResult:
    """Compila archivos .py en memoria y prohíbe imports de terceros no permitidos en automation/."""
    ws = Path(workspace_dir)
    py_files: list[Path] = []
    for folder in ("automation", "tests"):
        sub = ws / folder
        if sub.exists():
            py_files.extend(sorted(sub.rglob("*.py")))

    if not py_files:
        return CheckResult("python_syntax_and_stdlib", False, "No se encontraron archivos .py en automation/ o tests/")

    errors: list[str] = []
    for py_path in py_files:
        try:
            source = py_path.read_text(encoding="utf-8-sig")
            tree = ast.parse(source, filename=str(py_path), type_comments=True)
            compile(tree, str(py_path), "exec")
        except (OSError, SyntaxError, ValueError) as exc:
            errors.append(f"{py_path.relative_to(ws)}: error de sintaxis ({exc})")
            continue

        is_automation = py_path.is_relative_to(ws / "automation")
        if is_automation:
            allowed_tops = sys.stdlib_module_names | {"automation", "__future__"}
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        if top not in allowed_tops:
                            errors.append(
                                f"{py_path.relative_to(ws)}:{node.lineno}: import prohibido '{alias.name}' en automation/"
                            )
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    top = node.module.split(".")[0]
                    if top not in allowed_tops:
                        errors.append(
                            f"{py_path.relative_to(ws)}:{node.lineno}: from-import prohibido '{node.module}' en automation/"
                        )

    if errors:
        return CheckResult("python_syntax_and_stdlib", False, "; ".join(errors))
    return CheckResult("python_syntax_and_stdlib", True, f"{len(py_files)} archivos .py compilados (stdlib-only OK)")


def check_toml_and_configs(workspace_dir: Path, config_dir: Path) -> tuple[CheckResult, AppConfig | None]:
    """Valida pyproject.toml y carga/valida studio, cadence y channels."""
    ws = Path(workspace_dir)
    pyproject_path = ws / "pyproject.toml"
    if not pyproject_path.exists():
        return CheckResult("toml_and_configs", False, f"Falta '{pyproject_path}'"), None
    try:
        toml_data = tomllib.loads(pyproject_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        return CheckResult("toml_and_configs", False, f"Error en pyproject.toml: {exc}"), None

    project = toml_data.get("project")
    if project is None:
        project = {}
    if not isinstance(project, dict):
        return (
            CheckResult(
                "toml_and_configs",
                False,
                f"pyproject.toml [project] debe ser una tabla TOML, actual: {type(project).__name__}",
            ),
            None,
        )
    deps = project.get("dependencies")
    if deps is None:
        deps = []
    if not isinstance(deps, list):
        return (
            CheckResult(
                "toml_and_configs",
                False,
                f"pyproject.toml project.dependencies debe ser una lista, actual: {deps!r}",
            ),
            None,
        )
    if deps:
        return CheckResult("toml_and_configs", False, f"pyproject.toml debe tener dependencies = [], actual: {deps!r}"), None

    try:
        cfg = load_config(config_dir, dotenv_path=ws / ".env")
    except ConfigError as exc:
        return CheckResult("toml_and_configs", False, str(exc)), None

    return CheckResult("toml_and_configs", True, "pyproject.toml y config/*.json válidos"), cfg


def check_data_files(data_dir: Path) -> tuple[CheckResult, list[dict[str, Any]] | None]:
    """Valida data/topic_backlog.json (>=10 temas, 4 clústeres) y data/sample_metrics.json."""
    try:
        topics = load_backlog(data_dir)
    except Exception as exc:
        return CheckResult("data_files", False, str(exc)), None

    if len(topics) < 10:
        return CheckResult("data_files", False, f"topic_backlog.json requiere >= 10 temas (actual: {len(topics)})"), None

    ids = [str(t.get("id", "")) for t in topics]
    slugs = [str(t.get("slug", "")) for t in topics]
    if len(set(ids)) != len(ids) or any(not x for x in ids):
        return CheckResult("data_files", False, "IDs duplicados o vacíos en topic_backlog.json"), None
    if len(set(slugs)) != len(slugs) or any(not x for x in slugs):
        return CheckResult("data_files", False, "Slugs duplicados o vacíos en topic_backlog.json"), None
    bad_slugs = [x for x in slugs if not is_safe_identifier(x)]
    if bad_slugs:
        return CheckResult("data_files", False, f"Slugs inválidos o inseguros en topic_backlog.json: {bad_slugs!r}"), None

    clusters = {str(t.get("cluster", "")) for t in topics if t.get("cluster")}
    if len(clusters) < 4:
        return CheckResult("data_files", False, f"Se requieren los 4 clústeres representados, encontrados: {sorted(clusters)}"), None

    for t in topics:
        for req_key in (
            "cluster_nombre",
            "titulo",
            "meta_description",
            "palabra_clave_principal",
            "resumen_ejecutivo",
            "introduccion",
            "cta_estudio_local",
        ):
            val = t.get(req_key)
            if not isinstance(val, str) or not val.strip():
                return (
                    CheckResult(
                        "data_files",
                        False,
                        f"Tema '{t.get('id')}' requiere campo '{req_key}' como cadena no vacía",
                    ),
                    None,
                )
        car = t.get("carousel")
        if not isinstance(car, dict):
            return CheckResult("data_files", False, f"Tema '{t.get('id')}' campo 'carousel' debe ser un objeto JSON"), None
        slides = car.get("slides")
        if not isinstance(slides, list) or not (2 <= len(slides) <= 10):
            return CheckResult("data_files", False, f"Tema '{t.get('id')}' carousel fuera de rango 2..10"), None
        for s_idx, slide in enumerate(slides, start=1):
            if not isinstance(slide, dict):
                return CheckResult("data_files", False, f"Tema '{t.get('id')}' slide {s_idx} debe ser un objeto JSON"), None

    metrics_path = Path(data_dir) / "sample_metrics.json"
    try:
        load_metrics(metrics_path)
    except (MetricsError, UnicodeDecodeError) as exc:
        return CheckResult("data_files", False, str(exc)), None

    return CheckResult("data_files", True, f"{len(topics)} temas en {len(clusters)} clústeres + sample_metrics.json válidos"), topics


def _balanced_braces_ok(text: str) -> bool:
    cleaned = TOKEN_RE.sub("", text)
    return "{{" not in cleaned and "}}" not in cleaned


def check_templates(
    templates_dir: Path,
    config: AppConfig,
    topics: list[dict[str, Any]],
    data_dir: Path,
) -> CheckResult:
    """Verifica higiene de plantillas, ausencia de stubs y renderizado sin tokens {{...}} filtrados."""
    tpl_root = Path(templates_dir)
    if not tpl_root.exists():
        return CheckResult("templates_hygiene", False, f"Directorio no encontrado: '{tpl_root}'")

    files = sorted(
        p for p in tpl_root.rglob("*") if p.is_file() and p.suffix.lower() in {".md", ".svg"}
    )
    if not files:
        return CheckResult("templates_hygiene", False, f"No se encontraron plantillas .md/.svg en '{tpl_root}'")

    try:
        metrics = load_metrics(Path(data_dir) / "sample_metrics.json")
        kpi = compute_kpi_summary(metrics, date(2026, 11, 24))
    except (MetricsError, AutomationError, ValueError) as exc:
        return CheckResult("templates_hygiene", False, f"Error en métricas para plantillas: {exc}")

    metrics_raw = metrics
    kpi_fields = {
        "semana_inicio": str(metrics_raw.get("semana_inicio", "2026-11-16")),
        "semana_fin": str(metrics_raw.get("semana_fin", "2026-11-22")),
        "ig_alcance_total": str(kpi.reach),
        "ig_sends_dm": str(kpi.sends),
        "ig_sends_per_reach_pct": str(kpi.sends_per_reach_pct),
        "ig_guardados": str(kpi.saves),
        "ig_saves_per_reach_pct": str(kpi.saves_per_reach_pct),
        "ig_dm_keyword_total": str(kpi.dm_keyword_total),
        "fb_alcance_total": str(kpi.fb_reach),
        "fb_clics_blog": str(kpi.fb_blog_clicks),
        "fb_respuestas_eventos": str(kpi.fb_event_responses),
        "wp_articulos_publicados": str(kpi.wp_articles_published),
        "wp_sesiones_organicas": str(kpi.wp_organic_sessions),
        "wp_clics_cta": str(kpi.wp_whatsapp_or_booking_clicks),
        "wp_top_articulo_slug": str(kpi.wp_top_slug),
        "estudio_consultas_prueba": str(kpi.dm_trial_inquiries),
        "estudio_agendadas": str(kpi.booked_first_rides),
        "estudio_asistencias": str(kpi.attended_first_rides),
        "estudio_show_up_pct": str(kpi.show_up_pct),
        "estudio_conversiones": str(kpi.studio_conversions),
        "estudio_ocupacion_pct": str(kpi.studio_occupancy_pct),
    }
    errors: list[str] = []
    topic_contexts: list[tuple[str, dict[str, str], dict[str, str]]] = []
    for topic in topics:
        tid = str(topic.get("id", "?"))
        try:
            base_ctx = build_template_context(topic, config, run_date="2026-11-24")
        except (TemplateRenderError, AutomationError, ValueError) as exc:
            errors.append(f"{tid}: error al construir contexto ({exc})")
            continue
        topic_contexts.append((tid, base_ctx, {**base_ctx, **kpi_fields}))
    for tpl_path in files:
        rel = tpl_path.relative_to(tpl_root)
        try:
            raw = tpl_path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"{rel}: no se pudo leer ({exc})")
            continue

        if STUB_RE.search(raw):
            errors.append(f"{rel}: contiene marcador incompleto prohibido (TBD/TODO/[COMPLETAR]/...)")
        if not _balanced_braces_ok(raw):
            errors.append(f"{rel}: contiene llaves '{{{{' o '}}}}' malformadas o sin cerrar")

        is_svg = tpl_path.suffix.lower() == ".svg"
        is_kpi_tpl = tpl_path.name == "prompt_reporte_semanal.md"
        for topic_id, base_ctx, kpi_ctx in topic_contexts:
            ctx = kpi_ctx if is_kpi_tpl else base_ctx
            try:
                rendered = render_template_text(raw, ctx, escape_html=is_svg)
            except Exception as exc:
                errors.append(f"{rel} ({topic_id}): error al renderizar ({exc})")
                continue

            if LEAKED_TOKEN_RE.search(rendered):
                errors.append(f"{rel} ({topic_id}): filtró tokens sin resolver tras renderizar")
            if is_svg:
                try:
                    ET.fromstring(rendered)
                except ET.ParseError as exc:
                    errors.append(f"{rel} ({topic_id}): XML/SVG inválido ({exc})")

    if errors:
        return CheckResult("templates_hygiene", False, "; ".join(errors))
    return CheckResult(
        "templates_hygiene",
        True,
        f"{len(files)} plantillas validadas y renderizadas sin fugas ({len(topics)} temas)",
    )


def _is_dotenv_path(path: Path) -> bool:
    name_low = path.name.lower()
    return (
        name_low == ".env"
        or name_low.startswith(".env.")
        or path.suffix.lower() == ".env"
        or ".env." in name_low
    )


def scan_workspace_secrets(workspace_dir: Path, *, strict: bool = False) -> CheckResult:
    """Escanea el directorio de trabajo buscando credenciales reales expuestas."""
    ws = Path(workspace_dir)
    findings: list[str] = []

    for path in sorted(ws.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ws)
        if any(part in SKIP_SCAN_DIRS for part in rel.parts):
            continue
        if path.name == ".env" and not strict:
            continue
        is_dotenv = _is_dotenv_path(path)
        if not is_dotenv and path.suffix.lower() not in TEXT_SCAN_EXTENSIONS:
            continue

        try:
            content = path.read_text(encoding="utf-8-sig", errors="strict")
        except UnicodeDecodeError as exc:
            if is_dotenv:
                findings.append(f"{rel}: archivo .env con codificación UTF-8 inválida ({exc})")
            continue
        except OSError:
            continue

        for rule_name, pattern in SECRET_PATTERNS:
            for m in pattern.finditer(content):
                if rule_name in {"url_basic_auth", "auth_header_literal"} and m.lastindex and is_placeholder_value(m.group(1)):
                    continue
                findings.append(f"{rel}: patrón de secreto detectado ({rule_name})")
                break

        if is_dotenv:
            try:
                parsed_env = parse_dotenv(path)
            except ConfigError as exc:
                findings.append(f"{rel}: error de sintaxis en archivo .env ({exc})")
            else:
                for var_name, val in parsed_env.items():
                    var_low = var_name.lower()
                    if var_low.endswith("_env") or var_low == "env_var":
                        if not ENV_VAR_NAME_RE.match(val.strip()) and not is_placeholder_value(val):
                            findings.append(
                                f"{rel}: posible secreto o puntero env inválido en '{var_name}'"
                            )
                        continue
                    if _SENSITIVE_DOTENV_KEY_RE.match(var_name):
                        if not is_placeholder_value(val):
                            findings.append(f"{rel}: posible secreto asignado a '{var_name}'")
                        for rule_name, pattern in SECRET_PATTERNS:
                            m = pattern.search(val)
                            if m:
                                if (
                                    rule_name in {"url_basic_auth", "auth_header_literal"}
                                    and m.lastindex
                                    and is_placeholder_value(m.group(1))
                                ):
                                    continue
                                findings.append(
                                    f"{rel}: patrón de secreto detectado en '{var_name}' ({rule_name})"
                                )
                                break

        # Detectar asignaciones hardcoded tipo WP_APP_PASSWORD=secretoReal en archivos no-regex
        if path.suffix.lower() != ".py":
            suffix_low = path.suffix.lower()
            for match in SENSITIVE_ASSIGN_RE.finditer(content):
                var_name = match.group(1)
                unquoted_val = match.group(4)
                val = next((g for g in match.groups()[1:] if g is not None), "").strip()
                var_low = var_name.lower()
                if unquoted_val is not None and val.lower() in _BENIGN_UNQUOTED_LITERALS:
                    continue
                if var_low.endswith("_env") or var_low == "env_var":
                    if ENV_VAR_NAME_RE.match(val) or is_placeholder_value(val):
                        continue
                    findings.append(
                        f"{rel}: posible secreto o puntero env inválido en '{var_name}'"
                    )
                    continue
                if not is_placeholder_value(val):
                    findings.append(f"{rel}: posible secreto asignado a '{var_name}'")

            for raw_line in content.splitlines():
                line_match = _LINE_UNQUOTED_ASSIGN_RE.match(raw_line)
                if not line_match:
                    continue
                var_name = line_match.group(1)
                rhs = re.sub(r"\s+#.*$", "", line_match.group(2)).strip()
                if suffix_low == ".json":
                    if rhs.rstrip(",").strip().lower() in {"true", "false", "null"}:
                        continue
                elif rhs.lower() in _BENIGN_UNQUOTED_LITERALS:
                    continue
                var_low = var_name.lower()
                if var_low.endswith("_env") or var_low == "env_var":
                    if ENV_VAR_NAME_RE.match(rhs) or is_placeholder_value(rhs):
                        continue
                    findings.append(
                        f"{rel}: posible secreto o puntero env inválido en '{var_name}'"
                    )
                    continue
                if not is_placeholder_value(rhs):
                    findings.append(f"{rel}: posible secreto asignado a '{var_name}'")

            for match in JSON_SENSITIVE_KV_RE.finditer(content):
                k_name, val = match.group(1), match.group(2)
                k_low = k_name.lower()
                if k_low.endswith("_env") or k_low == "env_var":
                    if ENV_VAR_NAME_RE.match(val.strip()) or is_placeholder_value(val):
                        continue
                    findings.append(
                        f"{rel}: posible secreto o puntero env inválido en clave JSON '{k_name}'"
                    )
                    continue
                if not is_placeholder_value(val):
                    findings.append(f"{rel}: posible secreto literal en clave JSON '{k_name}'")

    if findings:
        return CheckResult("secret_scanner", False, "; ".join(findings))
    return CheckResult("secret_scanner", True, "0 secretos reales detectados")


def validate_workspace(
    workspace_dir: Path,
    config_dir: Path | None = None,
    *,
    strict_secrets: bool = False,
    data_dir: Path | None = None,
    templates_dir: Path | None = None,
) -> ValidationReport:
    """Ejecuta toda la batería de validación offline del workspace."""
    ws = Path(workspace_dir)
    cfg_dir = Path(config_dir) if config_dir is not None else (ws / "config")
    d_dir = Path(data_dir) if data_dir is not None else (ws / "data")
    tpl_dir = Path(templates_dir) if templates_dir is not None else (ws / "templates")

    checks: list[CheckResult] = []
    errors: list[str] = []
    warnings: list[str] = []

    c_py = check_python_syntax_and_stdlib(ws)
    checks.append(c_py)

    c_cfg, app_cfg = check_toml_and_configs(ws, cfg_dir)
    checks.append(c_cfg)

    c_data, topics = check_data_files(d_dir)
    checks.append(c_data)

    if app_cfg is not None and topics is not None:
        c_tpl = check_templates(tpl_dir, app_cfg, topics, d_dir)
        checks.append(c_tpl)
    else:
        checks.append(CheckResult("templates_hygiene", False, "Omitido por fallos previos en config o data"))

    c_sec = scan_workspace_secrets(ws, strict=strict_secrets)
    checks.append(c_sec)

    for chk in checks:
        if not chk.passed:
            errors.append(f"[{chk.name}] {chk.details}")

    return ValidationReport(
        passed=len(errors) == 0,
        checks=checks,
        errors=errors,
        warnings=warnings,
    )


__all__ = [
    "CheckResult",
    "FORBIDDEN_THIRD_PARTY_IMPORTS",
    "ValidationReport",
    "check_data_files",
    "check_python_syntax_and_stdlib",
    "check_templates",
    "check_toml_and_configs",
    "scan_workspace_secrets",
    "validate_workspace",
]
