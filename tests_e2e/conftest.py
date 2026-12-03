from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import pytest

WORKSPACE_ROOT: Path = Path(__file__).resolve().parent.parent

REQUIRED_ENV_VARS: tuple[str, ...] = (
    "WP_USERNAME",
    "WP_APP_PASSWORD",
    "META_PAGE_ID",
    "META_IG_USER_ID",
    "META_ACCESS_TOKEN",
    "ALLOW_LIVE_PUBLISH",
)

CLI_SUBCOMMANDS: tuple[str, ...] = (
    "validate",
    "run-cycle",
    "simulate",
    "weekly-report",
)

CORE_DOC_PATHS: tuple[str, ...] = (
    "docs/01_plan_crecimiento_fb_ig.md",
    "docs/02_evaluacion_estrategia_wordpress_neubox.md",
    "docs/03_estrategia_automatizaciones_agente.md",
    "docs/04_guia_configuracion_despliegue.md",
    "README.md",
)

EXPECTED_TEMPLATE_PATHS: tuple[str, ...] = (
    "templates/wordpress/articulo_educativo.md",
    "templates/wordpress/post_infografia.md",
    "templates/wordpress/post_video.md",
    "templates/wordpress/infografia_base.svg",
    "templates/instagram/reel_script.md",
    "templates/instagram/carousel_slides.md",
    "templates/instagram/stories_diarias.md",
    "templates/instagram/caption_local.md",
    "templates/facebook/post_comunidad_local.md",
    "templates/facebook/evento_rodada.md",
    "templates/facebook/post_articulo_blog.md",
    "templates/prompts/prompt_diario_agente.md",
    "templates/prompts/prompt_articulo_wp.md",
    "templates/prompts/prompt_atomizador_social.md",
    "templates/prompts/prompt_reporte_semanal.md",
)

EXPECTED_AUTOMATION_MODULES: tuple[str, ...] = (
    "automation/__init__.py",
    "automation/config_loader.py",
    "automation/cadence_engine.py",
    "automation/content_generator.py",
    "automation/publishers.py",
    "automation/kpi_reporter.py",
    "automation/validators.py",
    "automation/cli.py",
)

STDLIB_ONLY_FORBIDDEN_IMPORTS: frozenset[str] = frozenset(
    {
        "yaml",
        "pyyaml",
        "jsonschema",
        "ruff",
        "flake8",
        "requests",
        "pydantic",
        "dotenv",
        "python_dotenv",
        "httpx",
        "aiohttp",
    }
)

_SAFE_WIN_ENV_KEYS: tuple[str, ...] = (
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "TEMP",
    "TMP",
    "PATHEXT",
    "LOCALAPPDATA",
    "USERPROFILE",
    "SYSTEMDRIVE",
)

_SECRET_PLACEHOLDER_PREFIXES: tuple[str, ...] = (
    "CHANGE_ME",
    "YOUR_",
    "REPLACE_ME",
    "EJEMPLO",
    "EXAMPLE",
    "TU_",
    "REDACTED",
    "DUMMY_PLACEHOLDER",
    "***",
)

_TEST_ONLY_SECRET_PREFIXES: tuple[str, ...] = (
    "SYNTHETIC_",
    "DUMMY_",
)

_TEST_ONLY_SECRET_VALUES: frozenset[str] = frozenset(
    {
        "abc=123==",
    }
)

_SECRET_VALUE_ALLOWLIST: frozenset[str] = frozenset(
    {
        "WP_USERNAME",
        "WP_APP_PASSWORD",
        "META_PAGE_ID",
        "META_IG_USER_ID",
        "META_ACCESS_TOKEN",
        "ALLOW_LIVE_PUBLISH",
        "NONE",
        "NULL",
        "FALSE",
        "TRUE",
        "REDACTED",
    }
)

_ENV_POINTER_KEY_NAMES: frozenset[str] = frozenset(
    {
        "env_var",
        "password_env",
        "access_token_env",
        "wp_password_env",
        "meta_access_token_env",
        "api_key_env",
    }
)

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "github_pat",
        re.compile(
            r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"
        ),
    ),
    ("meta_token", re.compile(r"\bEAA[A-Za-z0-9]{16,}\b")),
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("google_api", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "private_key",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    ),
    (
        "basic_auth_url",
        re.compile(r"https?://[^:\s/@`'\"<>]+:[^\s/`'\"<>]+@[^@\s/`'\"<>]+"),
    ),
    (
        "auth_header",
        re.compile(
            r"(?:Authorization\s*:\s*(?:Basic|Bearer)\s+|(?-i:\b(?:Basic|Bearer))\s+|(?i:\b(?:Basic|Bearer))\s+(?=[A-Za-z0-9+/=._-]*[0-9+/=_=-]))([A-Za-z0-9+/=._-]{8,})"
        ),
    ),
    (
        "hardcoded_secret_assign",
        re.compile(
            r"""(?:^|[\s,{&?])['"]?([A-Za-z0-9_]*(?:PASSWORD|TOKEN|SECRET|API_KEY)|[A-Za-z0-9_]*_ENV|ENV_VAR)['"]?[ \t]*[:=][ \t]*(?:"((?:[^"\\\r\n]|\\.)*)"|'((?:[^'\\\r\n]|\\.)*)'|([^\s'"#,}&]+(?:[ \t]+[^\s'"#,}&]+)*))""",
            re.IGNORECASE,
        ),
    ),
]

_DOTENV_UNQUOTED_ASSIGN_RE = re.compile(
    r"^[ \t]*(?:export[ \t]+)?([A-Za-z0-9_]*(?:PASSWORD|TOKEN|SECRET|API_KEY)|[A-Za-z0-9_]*_ENV|ENV_VAR)[ \t]*=[ \t]*([^'\"\s\r\n][^\r\n]*)$",
    re.IGNORECASE,
)
_SAFE_PLACEHOLDER_BODY_RE = re.compile(r"^[A-Za-z0-9_.*-]+$")
_ENV_VAR_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")

_STUB_WORDS_RE = re.compile(r"\b(?:TBD|TODO|FIXME|XXX)\b")
_BRACKET_STUBS_RE = re.compile(
    r"\[(?:COMPLETAR|INSERTAR|PENDIENTE|PLACEHOLDER|REEMPLAZAR|POR DEFINIR|TBD|TODO)[^\]]*\]",
    re.IGNORECASE,
)
_CHANGE_ME_RE = re.compile(r"\bCHANGE_ME_[A-Z0-9_]+\b")
_JINJA_VAR_RE = re.compile(r"\{\{[^{}]+\}\}")

PLACEHOLDER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("stub_words", _STUB_WORDS_RE),
    ("bracket_stubs", _BRACKET_STUBS_RE),
    ("change_me", _CHANGE_ME_RE),
    ("unrendered_jinja", _JINJA_VAR_RE),
]

_TEXT_SCAN_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".json",
        ".jsonl",
        ".toml",
        ".md",
        ".svg",
        ".html",
        ".txt",
        ".yml",
        ".yaml",
        ".env",
        ".example",
    }
)

_DEFAULT_STAGE_IGNORE = shutil.ignore_patterns(
    "__pycache__",
    ".pytest_cache",
    "*.pyc",
    "*.pyo",
    ".env",
    "outbox",
    "state",
    "*.local.json",
    ".git",
    "tests_e2e",
)

_SPANISH_MARKERS: frozenset[str] = frozenset(
    {
        "el",
        "la",
        "los",
        "las",
        "de",
        "del",
        "en",
        "para",
        "con",
        "por",
        "que",
        "como",
        "una",
        "uno",
        "estudio",
        "spinning",
        "clase",
        "clases",
        "contenido",
        "publicacion",
        "publicaciones",
        "redes",
        "local",
        "articulo",
        "articulos",
        "rodada",
        "reserva",
        "reservas",
        "frecuencia",
        "estrategia",
        "negocio",
        "usuario",
        "prueba",
        "datos",
        "archivo",
        "archivos",
        "automatizacion",
        "salon",
        "presencial",
        "reporte",
        "semanal",
        "primera",
    }
)

_ENGLISH_MARKERS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "this",
        "that",
        "from",
        "your",
        "will",
        "are",
        "not",
        "have",
        "should",
        "would",
        "about",
        "into",
        "which",
        "their",
        "there",
        "these",
        "those",
        "because",
        "between",
    }
)


@dataclass(frozen=True)
class CLIResult:
    returncode: int
    stdout: str
    stderr: str
    args: tuple[str, ...]
    cwd: Path
    elapsed_s: float


def resolve_workspace_root() -> Path:
    override = os.environ.get("E2E_TARGET_ROOT", "").strip()
    if override:
        return Path(override).resolve()
    return WORKSPACE_ROOT


@pytest.fixture
def workspace_root() -> Path:
    return resolve_workspace_root()


def build_clean_env(
    cwd: Path, env_overrides: dict[str, str | None] | None = None
) -> dict[str, str]:
    env: dict[str, str] = {}
    for key in _SAFE_WIN_ENV_KEYS:
        val = os.environ.get(key)
        if val is not None:
            env[key] = val

    sys_root = env.get("SYSTEMROOT", r"C:\Windows")
    py_dir = str(Path(sys.executable).parent)
    env["PATH"] = f"{py_dir}{os.pathsep}{sys_root}\\System32"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(cwd)

    if env_overrides:
        for k, v in env_overrides.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = str(v)
    return env


def run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env_overrides: dict[str, str | None] | None = None,
    timeout: int = 30,
) -> CLIResult:
    target_cwd = cwd if cwd is not None else resolve_workspace_root()
    cmd = [sys.executable, "-m", "automation.cli", *args]
    t0 = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=str(target_cwd),
        env=build_clean_env(target_cwd, env_overrides),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        shell=False,
    )
    elapsed = time.monotonic() - t0
    return CLIResult(
        returncode=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
        args=tuple(args),
        cwd=target_cwd,
        elapsed_s=elapsed,
    )


def stage_workspace(
    tmp_path: Path,
    *,
    folder_name: str = "Mkt Organico Stage",
    include_docs: bool = True,
    source_root: Path | None = None,
) -> Path:
    src_root = source_root if source_root is not None else resolve_workspace_root()
    dest = tmp_path / folder_name
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    dirs_to_copy = ["automation", "config", "data", "templates"]
    files_to_copy = [".env.example", ".gitignore", "pyproject.toml"]
    if include_docs:
        dirs_to_copy.extend(["docs", "tests"])
        files_to_copy.append("README.md")

    for d_name in dirs_to_copy:
        src_dir = src_root / d_name
        if src_dir.is_dir():
            shutil.copytree(src_dir, dest / d_name, ignore=_DEFAULT_STAGE_IGNORE)

    for f_name in files_to_copy:
        src_file = src_root / f_name
        if src_file.is_file():
            shutil.copy2(src_file, dest / f_name)

    return dest


stage_workspace_copy = stage_workspace


@pytest.fixture
def staged_workspace(tmp_path: Path, workspace_root: Path) -> Path:
    return stage_workspace(tmp_path, source_root=workspace_root)


def mutate_json(path: Path, mutator: Callable[[Any], Any]) -> Path:
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    updated = mutator(data)
    if updated is None:
        updated = data
    path.write_text(
        json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return path


def normalize_es(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return stripped.lower()


def semantic_groups_present(text: str, groups: dict[str, list[str]]) -> list[str]:
    norm = normalize_es(text)
    missing: list[str] = []
    for group_name, patterns in groups.items():
        if not any(re.search(pat, norm) for pat in patterns):
            missing.append(group_name)
    return missing


def _strip_code_blocks_and_backticks(text: str) -> str:
    no_fenced = re.sub(r"```[\s\S]*?```", " ", text)
    return re.sub(r"`[^`\n]+`", " ", no_fenced)


def is_natural_spanish(text: str, *, min_spanish_tokens: int = 8) -> bool:
    prose = _strip_code_blocks_and_backticks(text)
    tokens = re.findall(r"[a-z]+", normalize_es(prose))
    es_count = sum(1 for tok in tokens if tok in _SPANISH_MARKERS)
    en_count = sum(1 for tok in tokens if tok in _ENGLISH_MARKERS)
    return es_count >= min_spanish_tokens and es_count > en_count


def _is_allowlisted_secret_match(
    rule_name: str,
    line: str,
    match_text: str,
    groups: tuple[str, ...],
    *,
    is_py: bool = False,
    is_test_py: bool = False,
) -> bool:
    if rule_name in {
        "github_pat",
        "meta_token",
        "openai_key",
        "google_api",
        "aws_key",
        "private_key",
    }:
        return False

    if rule_name == "basic_auth_url":
        if "://" in match_text and "@" in match_text:
            creds = match_text.split("://", 1)[1].rsplit("@", 1)[0]
            if ":" in creds:
                pw_part = creds.split(":", 1)[1]
                pw_up = pw_part.upper()
                pw_low = pw_part.lower()
                if any(pw_up.startswith(p) for p in _SECRET_PLACEHOLDER_PREFIXES) and bool(
                    _SAFE_PLACEHOLDER_BODY_RE.fullmatch(pw_part)
                ):
                    return True
                if (pw_part.startswith("<") and pw_part.endswith(">")) or (
                    pw_part.startswith("{{") and pw_part.endswith("}}")
                ):
                    return True
                if pw_low in {
                    "password",
                    "pass",
                    "clave",
                    "contrasena",
                    "contraseña",
                    "secret",
                    "tu_password",
                    "tu_clave",
                }:
                    return True
        return False

    if rule_name == "auth_header" and groups and groups[0]:
        tok_clean = groups[0].strip()
        tok_up = tok_clean.upper()
        if tok_up in _SECRET_VALUE_ALLOWLIST or (
            any(tok_up.startswith(p) for p in _SECRET_PLACEHOLDER_PREFIXES)
            and bool(_SAFE_PLACEHOLDER_BODY_RE.fullmatch(tok_clean))
        ):
            return True
        if is_test_py and (
            tok_clean in _TEST_ONLY_SECRET_VALUES
            or any(tok_up.startswith(p) for p in _TEST_ONLY_SECRET_PREFIXES)
        ):
            return True
        return False

    if rule_name == "hardcoded_secret_assign" and len(groups) >= 4:
        key_name = groups[0]
        dq_val, sq_val, uq_val = groups[1], groups[2], groups[3]
        if dq_val is not None:
            quote_char, val = '"', dq_val
        elif sq_val is not None:
            quote_char, val = "'", sq_val
        else:
            quote_char, val = "", (uq_val or "")
        key_low = key_name.lower()
        val_clean = val.strip()
        if key_low.endswith("_env") or key_low in _ENV_POINTER_KEY_NAMES:
            if _ENV_VAR_NAME_RE.fullmatch(val_clean) or (
                any(val_clean.upper().startswith(p) for p in _SECRET_PLACEHOLDER_PREFIXES)
                and bool(_SAFE_PLACEHOLDER_BODY_RE.fullmatch(val_clean))
            ):
                return True
        if is_py:
            stripped_line = line.lstrip()
            if re.fullmatch(r"['\"]?\s*[+,]\s*['\"]?", val_clean):
                return True
            if not quote_char:
                if stripped_line.startswith("#") and val_clean in {
                    "secretoReal",
                    "secretoReal en archivos no-regex",
                }:
                    return True
                if not stripped_line.startswith("#"):
                    return True
        if is_test_py:
            val_up_test = val_clean.upper()
            if val_clean in {"EAA", "EAAB"} and (" + " in line or "+ " in line):
                return True
            if val_clean in _TEST_ONLY_SECRET_VALUES or any(
                val_up_test.startswith(p) for p in _TEST_ONLY_SECRET_PREFIXES
            ):
                return True

        if not val_clean:
            return True

        val_up = val_clean.upper()
        if val_up in _SECRET_VALUE_ALLOWLIST:
            return True
        if any(val_up.startswith(p) for p in _SECRET_PLACEHOLDER_PREFIXES) and bool(
            _SAFE_PLACEHOLDER_BODY_RE.fullmatch(val_clean)
        ):
            return True
        if (
            (val_clean.startswith("<") and val_clean.endswith(">"))
            or (val_clean.startswith("${") and val_clean.endswith("}"))
            or (val_clean.startswith("{{") and val_clean.endswith("}}"))
        ):
            return True
        if val_up.startswith(("OS.ENVIRON", "ENV.")):
            return True
        return False

    return False


def scan_secrets(
    target: Path | str, *, ignore_dirs: set[str] | None = None
) -> list[str]:
    findings: list[str] = []

    def _scan_text(
        label: str, content: str, *, is_py: bool = False, is_test_py: bool = False
    ) -> None:
        for lineno, line in enumerate(content.splitlines(), start=1):
            line_flagged_assign = False
            for rule_name, pattern in SECRET_PATTERNS:
                for m in pattern.finditer(line):
                    if _is_allowlisted_secret_match(
                        rule_name,
                        line,
                        m.group(0),
                        m.groups(),
                        is_py=is_py,
                        is_test_py=is_test_py,
                    ):
                        continue
                    findings.append(f"{label}:{lineno}:{rule_name}")
                    if rule_name == "hardcoded_secret_assign":
                        line_flagged_assign = True
            if not is_py and not line_flagged_assign:
                m_env = _DOTENV_UNQUOTED_ASSIGN_RE.match(line)
                if m_env:
                    env_val = re.sub(r"\s+#.*$", "", m_env.group(2)).strip()
                    if not _is_allowlisted_secret_match(
                        "hardcoded_secret_assign",
                        line,
                        m_env.group(0),
                        (m_env.group(1), None, None, env_val),
                        is_py=False,
                        is_test_py=False,
                    ):
                        findings.append(f"{label}:{lineno}:hardcoded_secret_assign")

    if isinstance(target, str):
        _scan_text("<string>", target)
        return findings

    path = Path(target)
    if path.is_file():
        is_py = path.suffix.lower() == ".py"
        is_test_py = is_py and ("tests" in path.parts or "tests_e2e" in path.parts)
        _scan_text(
            str(path),
            path.read_text(encoding="utf-8", errors="replace"),
            is_py=is_py,
            is_test_py=is_test_py,
        )
        return findings

    if not path.is_dir():
        return findings

    if ignore_dirs is not None:
        skip_dirs = ignore_dirs
    elif (path / "automation").is_dir() or path.resolve() == WORKSPACE_ROOT:
        skip_dirs = {".git", "__pycache__", ".pytest_cache", "outbox", "state", "tests_e2e"}
    else:
        skip_dirs = {".git", "__pycache__", ".pytest_cache", "tests_e2e"}

    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        root_path = Path(root)
        for fname in sorted(files):
            fpath = root_path / fname
            is_env_or_git = fname.startswith(".env") or fname == ".gitignore"
            if fpath.suffix.lower() in _TEXT_SCAN_EXTENSIONS or is_env_or_git:
                try:
                    content = fpath.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                is_py = fpath.suffix.lower() == ".py"
                is_test_py = is_py and (
                    "tests" in fpath.parts or "tests_e2e" in fpath.parts
                )
                _scan_text(
                    str(fpath), content, is_py=is_py, is_test_py=is_test_py
                )
    return findings


def scan_placeholders(
    text: str,
    *,
    allow_template_vars: bool = False,
    allow_change_me: bool = False,
    allow_backtick_template_meta: bool = False,
) -> list[str]:
    hits: list[str] = []
    for pat in (_STUB_WORDS_RE, _BRACKET_STUBS_RE):
        hits.extend(m.group(0) for m in pat.finditer(text))
    if not allow_change_me:
        hits.extend(m.group(0) for m in _CHANGE_ME_RE.finditer(text))
    if not allow_template_vars:
        jinja_target = (
            _strip_code_blocks_and_backticks(text)
            if allow_backtick_template_meta
            else text
        )
        hits.extend(m.group(0) for m in _JINJA_VAR_RE.finditer(jinja_target))
    return hits


def find_unresolved_placeholders(
    text: str, *, allow_backtick_template_meta: bool = False
) -> list[str]:
    return scan_placeholders(
        text,
        allow_template_vars=False,
        allow_change_me=False,
        allow_backtick_template_meta=allow_backtick_template_meta,
    )


def extract_static_repo_refs(text: str) -> list[str]:
    refs: list[str] = []
    seen: set[str] = set()
    runtime_exact = {
        "outbox",
        "state",
        "__pycache__",
        ".pytest_cache",
        "tests_e2e",
        ".env",
        "config/studio.json",
        "config/channels.json",
    }
    runtime_prefixes = (
        "outbox/",
        "state/",
        "__pycache__/",
        ".pytest_cache/",
        "tests_e2e/",
        ".env/",
    )

    def _add(raw_ref: str) -> None:
        cleaned = raw_ref.strip().lstrip(",;:\"'()[]` ").rstrip(".,;:\"'()[]` ")
        if cleaned.startswith("./"):
            cleaned = cleaned[2:]
        cleaned = cleaned.split("#", 1)[0].split("?", 1)[0].rstrip("/")
        if not cleaned or cleaned in {".", ".."}:
            return
        if cleaned.startswith(("http://", "https://", "mailto:", "#")):
            return
        if any(ch in cleaned for ch in ("*", "{", "}", "<", ">", " ")):
            return
        if (
            cleaned in runtime_exact
            or cleaned.startswith(runtime_prefixes)
            or (cleaned.startswith(".env.") and cleaned != ".env.example")
            or cleaned.endswith(".local.json")
        ):
            return
        if cleaned not in seen:
            seen.add(cleaned)
            refs.append(cleaned)

    for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", text):
        _add(m.group(1))

    repo_token_re = re.compile(
        r"`((?:docs|config|data|templates|automation|tests)/"
        r"(?:(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.[A-Za-z0-9]+|(?:[A-Za-z0-9_.-]+/)*)|"
        r"README\.md|\.env\.example|\.gitignore|pyproject\.toml)`"
    )
    for m in repo_token_re.finditer(text):
        _add(m.group(1))

    no_urls = re.sub(r"https?://[^\s)\]>\"'`]+", " ", text)
    unbackticked_re = re.compile(
        r"(?<![A-Za-z0-9_./:-])"
        r"((?:docs|config|data|templates|automation|tests)/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.[A-Za-z0-9]+"
        r"|README\.md|\.env\.example|\.gitignore|pyproject\.toml)"
        r"(?![A-Za-z0-9_/-]|\.[A-Za-z0-9_])"
    )
    for m in unbackticked_re.finditer(no_urls):
        _add(m.group(1))

    return refs


def repo_ref_exists(
    ref: str, *, workspace_root: Path, doc_path: Path | None = None
) -> bool:
    ws_resolved = workspace_root.resolve()
    root_candidate = (ws_resolved / ref).resolve()
    try:
        if root_candidate.is_relative_to(ws_resolved) and root_candidate.exists():
            return True
    except ValueError:
        pass
    if doc_path is not None:
        doc_candidate = (doc_path.resolve().parent / ref).resolve()
        try:
            if doc_candidate.is_relative_to(ws_resolved) and doc_candidate.exists():
                return True
        except ValueError:
            pass
    return False


def parse_cli_help_subcommands(help_text: str) -> set[str]:
    m = re.search(r"\{([^}]+)\}", help_text)
    if m:
        cmds = {part.strip() for part in m.group(1).split(",") if part.strip()}
        if cmds:
            return cmds
    return set(CLI_SUBCOMMANDS)


def extract_documented_cli_subcommands(text: str) -> set[str]:
    return set(
        re.findall(
            r"(?:python(?:\.exe|3)?\s+)?-m\s+automation\.cli[ \t]+([a-z][a-z0-9_-]*)",
            text,
        )
    )


def extract_markdown_links(text: str) -> list[str]:
    links: list[str] = []
    for m in re.finditer(r"\[[^\]]+\]\(([^)\s]+)\)", text):
        target = m.group(1).strip()
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target_no_anchor = target.split("#", 1)[0]
        if target_no_anchor:
            links.append(target_no_anchor)
    return links


def assert_valid_svg(svg_path: Path, *, allow_template_vars: bool = False) -> None:
    assert svg_path.is_file(), f"Missing SVG file: {svg_path}"
    raw = svg_path.read_text(encoding="utf-8")
    assert not scan_placeholders(
        raw, allow_template_vars=allow_template_vars, allow_change_me=False
    ), f"Unresolved placeholders in SVG: {svg_path}"
    root = ET.fromstring(raw)
    assert root.tag.lower().endswith("svg"), f"Root tag is not <svg>: {root.tag}"
    has_dims = "viewBox" in root.attrib or (
        "width" in root.attrib and "height" in root.attrib
    )
    assert has_dims, f"SVG missing viewBox or width/height: {svg_path}"
    assert len(list(root)) >= 1, f"SVG has no child elements: {svg_path}"


def assert_clean_spanish_utf8(path: Path) -> str:
    assert path.is_file(), f"Missing file: {path}"
    text = path.read_text(encoding="utf-8", errors="strict")
    assert text.strip(), f"File is empty: {path}"
    assert "\ufffd" not in text, f"Replacement character U+FFFD found in {path}"
    for bad in ("Ã¡", "Ã©", "Ã­", "Ã³", "Ãº", "Ã±", "Ã¼", "Â¿", "Â¡"):
        assert bad not in text, f"Mojibake sequence {bad!r} found in {path}"
    return text


def collect_outbox_artifacts(out_dir: Path) -> dict[str, list[Path]]:
    groups: dict[str, list[Path]] = {
        "json": [],
        "jsonl": [],
        "md": [],
        "html": [],
        "svg": [],
        "other": [],
    }
    if not out_dir.exists():
        return groups
    for p in sorted(out_dir.rglob("*")):
        if not p.is_file():
            continue
        ext = p.suffix.lower().lstrip(".")
        if ext in groups:
            groups[ext].append(p)
        else:
            groups["other"].append(p)
    return groups


def load_audit_entries(out_dir: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    if not out_dir.exists():
        return entries
    jsonl_files = sorted(out_dir.rglob("*.jsonl"))
    for jf in jsonl_files:
        for lineno, line in enumerate(
            jf.read_text(encoding="utf-8").splitlines(), start=1
        ):
            stripped = line.strip()
            if not stripped:
                continue
            parsed = json.loads(stripped)
            assert isinstance(
                parsed, dict
            ), f"Non-dict JSONL line in {jf}:{lineno}"
            entries.append(parsed)
    return entries


_NON_EMISSION_STATUSES: frozenset[str] = frozenset(
    {
        "skipped",
        "skip",
        "skipped_idempotent",
        "already_published",
        "noop",
        "no_op",
        "dry_run_skip",
        "error",
        "failed",
        "refused",
        "blocked",
    }
)

_URL_OR_EP_KEYS: tuple[str, ...] = (
    "endpoint",
    "url",
    "path",
    "route",
    "target_url",
    "uri",
)

_HTTP_ENDPOINT_MARKERS: tuple[str, ...] = (
    "/wp-json/wp/v2/",
    "/media_publish",
    "/media",
    "/feed",
    "/photos",
    "/videos",
)


def _record_endpoint_str(obj: dict[str, Any]) -> str:
    parts: list[str] = []
    for k, v in obj.items():
        if str(k).lower() in _URL_OR_EP_KEYS and isinstance(v, str) and v.strip():
            parts.append(v.strip())
    return " ".join(parts)


def _is_non_emission_record(obj: dict[str, Any]) -> bool:
    for k in ("status", "event", "action", "outcome"):
        val = obj.get(k)
        if isinstance(val, str) and val.strip().lower() in _NON_EMISSION_STATUSES:
            return True
    return False


def _has_nested_http_record(obj: dict[str, Any]) -> bool:
    for v in obj.values():
        if isinstance(v, dict):
            if _record_endpoint_str(v) or _looks_like_http_record(v):
                return True
        elif isinstance(v, list):
            for item in v:
                if isinstance(item, dict) and (
                    _record_endpoint_str(item) or _looks_like_http_record(item)
                ):
                    return True
    return False


def _looks_like_http_record(obj: dict[str, Any]) -> bool:
    if _is_non_emission_record(obj):
        return False

    body_keys = {"payload", "body", "json", "data", "params", "request_body", "body_preview"}
    lower_keys = {str(k).lower() for k in obj}
    has_method_or_body = "method" in lower_keys or bool(lower_keys & body_keys)

    ep_str = _record_endpoint_str(obj).lower()
    if ep_str:
        if not has_method_or_body:
            return False
        return any(m in ep_str for m in _HTTP_ENDPOINT_MARKERS) or (
            "graph.facebook.com" in ep_str and "fields=status_code" in ep_str
        )

    if _has_nested_http_record(obj):
        return False

    if not has_method_or_body:
        return False

    serialized = json.dumps(obj, ensure_ascii=False)
    return any(
        m in serialized
        for m in (*_HTTP_ENDPOINT_MARKERS, "media_type", "scheduled_publish_time")
    )


def extract_http_payloads(out_dir: Path) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    if not out_dir.exists():
        return payloads

    def _walk(
        node: Any, source_file: Path, inherited_channel: str | None = None
    ) -> None:
        if isinstance(node, dict):
            if _is_non_emission_record(node):
                return
            node_ch = (
                str(node["channel"]).strip()
                if isinstance(node.get("channel"), str) and node.get("channel")
                else inherited_channel
            )
            if _looks_like_http_record(node):
                rec = {"_source_file": str(source_file), **node}
                if node_ch and not rec.get("channel"):
                    rec["channel"] = node_ch
                payloads.append(rec)
                return
            for val in node.values():
                _walk(val, source_file, node_ch)
        elif isinstance(node, list):
            for item in node:
                _walk(item, source_file, inherited_channel)

    for jf in sorted(out_dir.rglob("*.json")):
        try:
            parsed = json.loads(jf.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        _walk(parsed, jf)

    for jlf in sorted(out_dir.rglob("*.jsonl")):
        for line in jlf.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            _walk(parsed, jlf)

    return payloads


def payload_text(record: dict[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False)


def payload_channel(record: dict[str, Any]) -> str | None:
    ep = _record_endpoint_str(record).lower()
    if "/wp-json/wp/v2/" in ep:
        return "wp"
    if (
        "/media_publish" in ep
        or "ig-user" in ep
        or "ig_user" in ep
        or re.search(
            r"/v\d+\.\d+/(?:\{[^}]+\}|change_me[^/]*|\d+)/media(?:[/?]|$)", ep
        )
        or ep.rstrip("/").endswith("/media")
        or "/media?" in ep
        or "fields=status_code" in ep
    ):
        return "ig"
    if any(marker in ep for marker in ("/feed", "/photos", "/videos")):
        return "fb"

    ch = str(record.get("channel", "")).strip().lower()
    if ch in {"wp", "wordpress"}:
        return "wp"
    if ch in {"ig", "instagram"}:
        return "ig"
    if ch in {"fb", "facebook"}:
        return "fb"

    body = payload_body_dict(record)
    if (
        "is_carousel_item" in body
        or "media_type" in body
        or "creation_id" in body
    ):
        return "ig"
    if "scheduled_publish_time" in body:
        return "fb"

    txt = payload_text(record).lower()
    if "/wp-json/wp/v2/" in txt:
        return "wp"
    return None


_PAYLOAD_WRAPPER_KEYS: tuple[str, ...] = (
    "body",
    "request_body",
    "json",
    "payload",
    "data",
    "params",
)

_DIRECT_PAYLOAD_FIELDS: tuple[str, ...] = (
    "caption",
    "media_type",
    "children",
    "status",
    "message",
    "published",
    "scheduled_publish_time",
    "title",
    "content",
    "image_url",
    "video_url",
    "alt_text",
    "link",
    "is_carousel_item",
    "creation_id",
)


def payload_body_dict(record: dict[str, Any]) -> dict[str, Any]:
    current = record
    seen_ids: set[int] = set()
    for _ in range(16):
        obj_id = id(current)
        if obj_id in seen_ids:
            break
        seen_ids.add(obj_id)
        if any(field in current for field in _DIRECT_PAYLOAD_FIELDS):
            if "status" in current and not any(
                f in current for f in _DIRECT_PAYLOAD_FIELDS if f != "status"
            ):
                pass
            else:
                return current
        next_dict: dict[str, Any] | None = None
        for key in _PAYLOAD_WRAPPER_KEYS:
            val = current.get(key)
            if isinstance(val, dict):
                next_dict = val
                break
        if next_dict is None:
            return current
        current = next_dict
    return current


# ---------------------------------------------------------------------------
# Shared Semantic Document Validators (F1-F4, F9) used by Tier 1 & Tier 2
# ---------------------------------------------------------------------------


def validate_doc_substance(
    doc_text: str,
    label: str,
    *,
    min_lines: int = 15,
    min_words: int = 200,
    min_headings: int = 2,
    min_heading_levels: int = 1,
) -> None:
    lines = [ln for ln in doc_text.splitlines() if ln.strip()]
    assert len(lines) >= min_lines, (
        f"{label} too short: {len(lines)} non-empty lines (<{min_lines})"
    )
    words = len(re.findall(r"\w+", doc_text))
    assert words >= min_words, (
        f"{label} lacks substantive prose: {words} words (<{min_words})"
    )
    headings = re.findall(r"^(#{1,3})\s+\S+", doc_text, flags=re.MULTILINE)
    assert len(headings) >= min_headings, (
        f"{label} needs >={min_headings} headings, got {len(headings)}"
    )
    levels = len({len(h) for h in headings})
    assert levels >= min_heading_levels, (
        f"{label} needs >={min_heading_levels} heading levels, got {levels}"
    )


def validate_f1_structure_and_hygiene(doc_text: str) -> None:
    validate_doc_substance(
        doc_text,
        "docs/01",
        min_lines=15,
        min_words=200,
        min_headings=2,
        min_heading_levels=2,
    )
    assert is_natural_spanish(doc_text), "docs/01 is not natural Spanish prose"
    placeholders = find_unresolved_placeholders(
        doc_text, allow_backtick_template_meta=True
    )
    assert not placeholders, f"docs/01 has unresolved placeholders: {placeholders}"


def validate_f1_local_discoverability(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "physical_in_person": [r"estudio\s+fisico|presencial|salon\s+de\s+spinning|estudio\s+local"],
            "gbp_maps": [r"google\s+business|gbp|google\s+maps"],
            "geotags_zone": [r"geotag|geoetiqueta|ubicacion|zona|colonia|vecindario"],
            "profile_caption_seo": [r"seo\s+(?:de|en)?\s*(?:perfil|bio|caption|busqueda)|palabras\s+clave"],
            "local_collabs": [r"collab|colaboracion|alianza|comercio\s+local|negocio\s+local"],
        },
    )
    assert not missing, f"docs/01 missing local discoverability concepts: {missing}"
    _online_only_pitch_re = re.compile(
        r"(?:"
        r"\b100%\s*(?:online|virtual|remoto|digital)\b|"
        r"\bsin\s+sede\s+fisica\b|"
        r"\bsin\s+(?:ubicacion|estudio|salon|local)\s+fisic[oa]\b|"
        r"\bsolo\s+(?:online|en\s+linea|virtual|por\s+zoom|por\s+streaming)\b|"
        r"\bclases?\s+(?:100%\s+)?online(?:\s+globales?)?(?:\s+por\s+(?:zoom|streaming))?\b|"
        r"\b(?:por|via)\s+(?:zoom|streaming)\b[^\n]{0,40}\bsin\s+(?:asistir|ir)\s+al\s+(?:salon|estudio)\b|"
        r"\bestudio\s+(?:100%\s+)?(?:virtual|online|remoto)\b"
        r")"
    )
    assert not _online_only_pitch_re.search(normalize_es(doc_text)), (
        "docs/01 contains online-only / non-physical pitch incompatible with in-person studio"
    )


def validate_f1_pillars_and_cadence(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "pillars": [r"pilar(?:es)?(?:\s+de\s+contenido)?|ejes?\s+(?:tematicos|de\s+contenido)"],
            "ig_reels": [r"\breels?\b"],
            "ig_carousels": [r"carrusel|carousel"],
            "ig_stories": [r"stories|historias"],
            "fb_groups": [r"grupos?\s+(?:de\s+facebook|locales|fb)|comunidad\s+local"],
            "fb_events": [r"eventos?\s+(?:de\s+facebook|locales|fb|rodada)|rodada"],
        },
    )
    assert not missing, f"docs/01 missing pillars/channel formats: {missing}"


def validate_f1_physical_ctas_and_dm_funnel(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "physical_cta": [r"clase\s+muestra|clase\s+de\s+prueba|primera\s+rodada|reserv|asistir|bici(?:cleta)?"],
            "dm_channel": [r"\bdm\b|mensaje\s+directo"],
            "dm_keyword": [r"palabra\s+clave|keyword"],
            "booking_bridge": [r"whatsapp|enlace|link\s+de\s+reserva|agenda"],
        },
    )
    assert not missing, f"docs/01 missing physical CTA / DM funnel concepts: {missing}"


def validate_f1_kpis_and_guardrails(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "reach_sends": [r"sends|envios|compartidos|reach|alcance"],
            "saves": [r"saves|guardados"],
            "conversion_kpis": [r"show[- ]?up|asistencia|reservas|mensajes\s+dm|conversion"],
            "guardrails": [r"guardrail|spam|pods?\s+fals|compra\s+de\s+seguidores|afirmacion(?:es)?\s+medicas|salud\s+responsable|limite"],
        },
    )
    assert not missing, f"docs/01 missing KPIs / guardrails concepts: {missing}"


def validate_f2_structure_and_target(doc_text: str) -> None:
    validate_doc_substance(
        doc_text,
        "docs/02",
        min_lines=15,
        min_words=200,
        min_headings=2,
        min_heading_levels=1,
    )
    assert is_natural_spanish(doc_text), "docs/02 is not natural Spanish prose"
    placeholders = find_unresolved_placeholders(
        doc_text, allow_backtick_template_meta=True
    )
    assert not placeholders, f"docs/02 has unresolved placeholders: {placeholders}"
    missing = semantic_groups_present(
        doc_text,
        {
            "domain": [r"clubspinning\.online"],
            "neubox": [r"neubox"],
            "reseller": [r"reseller|revendedor"],
        },
    )
    assert not missing, f"docs/02 missing domain/hosting references: {missing}"


def validate_f2_comparative_matrix(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "alt_social_only": [r"solo\s+redes|unicamente\s+redes|redes\s+sociales\s+solas"],
            "alt_static_landing": [r"landing(?:\s+page)?|sitio\s+estatico|html\s+estatico"],
            "dim_seo": [r"\bseo\b|posicionamiento|organico"],
            "dim_cost": [r"costo|coste|precio|inversion"],
            "dim_control": [r"control|propiedad|mantenimiento"],
        },
    )
    assert not missing, f"docs/02 missing comparative matrix concepts: {missing}"


def validate_f2_verdict(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "verdict_heading": [r"veredicto|conclusion|recomendacion"],
            "favorable_decision": [r"si\s+condicional|si\s+conviene|viable|recomendado|aporta\s+valor"],
            "conditions": [r"condicion|mitigacion|siempre\s+que|requisito"],
        },
    )
    assert not missing, f"docs/02 missing explicit verdict/mitigations: {missing}"
    norm = normalize_es(doc_text)
    assert not re.search(
        r"veredicto[^\n]{0,60}\bno\s+(?:montar|conviene|usar)\s+wordpress\b", norm
    ), "docs/02 contradicts favorable WordPress verdict"


def validate_f2_neubox_limits(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "inodes": [r"inodo|300[,.\s]?000"],
            "smtp": [r"\bsmtp\b|correo\s+saliente|wp\s+mail"],
            "waf_modsecurity": [r"modsecurity|\bwaf\b"],
            "php_cache": [r"\bphp\b|cache|rendimiento|optimiz"],
        },
    )
    assert not missing, f"docs/02 missing Neubox hosting constraint analysis: {missing}"


def validate_f2_conversion_rationale(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "local_traffic": [r"trafico|seo\s+local|busquedas"],
            "studio_conversion": [r"clase\s+muestra|clase\s+de\s+prueba|primera\s+rodada|whatsapp|reserv|practicar\s+spinning"],
        },
    )
    assert not missing, f"docs/02 missing traffic-to-studio conversion rationale: {missing}"


def validate_f3_cadence_2_to_3_days(doc_text: str) -> None:
    norm = normalize_es(doc_text)
    has_cadence = bool(
        re.search(
            r"cada\s+2\s*(?:-|–|a|o)\s*3\s+dias|2\s+a\s+3\s+dias|3\s+articulos\s+por\s+semana|lunes[^\n]{0,30}miercoles[^\n]{0,30}viernes",
            norm,
        )
    )
    assert has_cadence, "docs/02 missing explicit 2-3 day WordPress editorial cadence"


def validate_f3_multiformat(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "articles": [r"articulos?\s+(?:educativos?|de\s+valor|seo)|guias?"],
            "infographics": [r"infografia"],
            "lightweight_img": [r"\bsvg\b|\bwebp\b"],
            "external_video": [r"video[^\n]{0,80}(?:youtube|vimeo|embebid|extern)|(?:youtube|vimeo|embebid|extern)[^\n]{0,80}video"],
        },
    )
    assert not missing, f"docs/02 missing multi-format strategy concepts: {missing}"


def validate_f3_clusters_faq_cta(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "clusters": [r"cluster|pilares?\s+tematicos"],
            "faq_schema": [r"\bfaq\b|preguntas\s+frecuentes|schema"],
            "in_article_cta": [r"\bcta\b|llamado\s+a\s+la\s+accion"],
            "trial_offer": [r"clase\s+(?:muestra|de\s+prueba)|primera\s+rodada|reserv"],
        },
    )
    assert not missing, f"docs/02 missing SEO cluster/FAQ/CTA concepts: {missing}"


def validate_f3_flywheel(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "blog_to_social": [r"1[- ]a[- ]n|atomiz|reutiliz|flywheel"],
            "utm_tracking": [r"\butm\b"],
            "social_to_blog": [r"(?:dudas|preguntas|dms?|comentarios|redes)[^\n]{0,120}(?:articulo|blog|guia|contenido\s+web)|social\s*(?:->|a|hacia)\s*blog"],
        },
    )
    assert not missing, f"docs/02 missing bidirectional Blog<->Social flywheel: {missing}"


def validate_f3_og_https_bridge(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "open_graph": [r"open\s+graph|\bog:"],
            "https_media": [r"https[^\n]{0,100}(?:media|imagen|url|instagram|meta)|(?:media|imagen|url\s+publica)[^\n]{0,100}https"],
        },
    )
    assert not missing, f"docs/02 missing Open Graph / HTTPS media bridge: {missing}"


def validate_f4_structure_and_hygiene(doc_text: str) -> None:
    validate_doc_substance(
        doc_text,
        "docs/04",
        min_lines=15,
        min_words=200,
        min_headings=2,
        min_heading_levels=1,
    )
    assert is_natural_spanish(doc_text), "docs/04 is not natural Spanish prose"
    placeholders = find_unresolved_placeholders(
        doc_text, allow_backtick_template_meta=True
    )
    assert not placeholders, f"docs/04 has unresolved placeholders: {placeholders}"
    secrets = scan_secrets(doc_text)
    assert not secrets, f"docs/04 contains secret-like patterns: {secrets}"


def validate_f4_neubox_cpanel_ssl_php(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "whm_cpanel": [r"\bwhm\b|\bcpanel\b"],
            "autossl_https": [r"autossl|ssl|https://"],
            "php_version": [r"php[\s`*]*8\.[23]"],
            "sodium": [r"\bsodium\b"],
        },
    )
    assert not missing, f"docs/04 missing Neubox WHM/cPanel/AutoSSL/PHP setup: {missing}"


def validate_f4_wp_hardening(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "http_auth_htaccess": [r"http_authorization|htaccess"],
            "wp_cron": [r"disable_wp_cron"],
            "cpanel_cron": [r"cron\s+real|cron\s+de\s+cpanel|cron\s+job|wp-cron\.php"],
            "modsecurity": [r"modsecurity[^\n]{0,100}/wp-json/|/wp-json/[^\n]{0,100}modsecurity|modsecurity"],
            "inodes": [r"inodo"],
            "smtp": [r"wp\s+mail\s+smtp|\bsmtp\b"],
        },
    )
    assert not missing, f"docs/04 missing Neubox WP hardening items: {missing}"


def validate_f4_meta_and_env(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "system_user": [r"system\s+user|usuario\s+del\s+sistema"],
            "meta_permissions": [r"instagram_content_publish|pages_manage_posts"],
            "graph_version": [r"v2[2-9]\.0|graph\s+api"],
            "app_passwords": [r"application\s+password|contrasena(?:s)?\s+de\s+aplicacion"],
            "env_file": [r"\.env"],
        },
    )
    assert not missing, f"docs/04 missing Meta System User / Application Passwords / .env setup: {missing}"


def validate_f4_windows_execution(doc_text: str) -> None:
    missing = semantic_groups_present(
        doc_text,
        {
            "python_cli": [r"python\s+-m\s+automation\.cli"],
            "quoted_spaced_path": [r"\"[^\"]*mkt\s+organico[^\"]*\""],
            "task_scheduler": [r"programador\s+de\s+tareas|task\s+scheduler|schtasks"],
        },
    )
    assert not missing, f"docs/04 missing Windows execution / Task Scheduler steps: {missing}"


def validate_f9_rubric3_columns(doc03_text: str) -> None:
    missing = semantic_groups_present(
        doc03_text,
        {
            "frequency": [r"frecuencia|cadencia|diari|cada\s+2"],
            "inputs": [r"entradas?|inputs?"],
            "outputs": [r"salidas?|outputs?|entregables?"],
            "checkpoints": [r"puntos?\s+de\s+control|checkpoints?|validacion\s+humana|supervision"],
        },
    )
    assert not missing, f"docs/03 missing Rubric 3 attributes: {missing}"


def validate_f9_cadence_sync(doc03_text: str, cadence_data: dict[str, Any]) -> None:
    wp_cfg = cadence_data.get("wordpress") if isinstance(cadence_data.get("wordpress"), dict) else {}
    min_days = (
        cadence_data.get("wp_min_interval_days")
        if "wp_min_interval_days" in cadence_data
        else wp_cfg.get("wp_min_interval_days")
    )
    max_days = (
        cadence_data.get("wp_max_interval_days")
        if "wp_max_interval_days" in cadence_data
        else wp_cfg.get("wp_max_interval_days")
    )
    assert min_days == 2 and max_days == 3, (
        f"Unexpected WP interval in cadence.json: min={min_days}, max={max_days}"
    )
    norm = normalize_es(doc03_text)
    assert re.search(
        r"cada\s+2\s*(?:-|–|a|o)\s*3\s+dias|2\s+a\s+3\s+dias|3\s+articulos\s+por\s+semana",
        norm,
    ), "docs/03 does not describe 2-3 day WP cadence matching cadence.json"
    assert re.search(r"diari[ao]|todos\s+los\s+dias", norm), (
        "docs/03 does not describe daily FB/IG cadence"
    )
    assert re.search(r"semanal", norm), (
        "docs/03 does not describe weekly KPI cadence"
    )
