"""Carga y validación de configuración externalizada y variables de entorno (stdlib-only)."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from typing import Any, Mapping
import urllib.parse

from automation import AutomationError


class ConfigError(AutomationError, ValueError):
    """Error de esquema o validación en archivos de configuración."""


class SecretInConfigError(ConfigError):
    """Se detectó un posible secreto real o credencial embebida en configuración."""


WEEKDAY_MAP: dict[str, int] = {
    "0": 0,
    "mon": 0,
    "monday": 0,
    "lun": 0,
    "lunes": 0,
    "1": 1,
    "tue": 1,
    "tuesday": 1,
    "mar": 1,
    "martes": 1,
    "2": 2,
    "wed": 2,
    "wednesday": 2,
    "mie": 2,
    "mié": 2,
    "miercoles": 2,
    "miércoles": 2,
    "3": 3,
    "thu": 3,
    "thursday": 3,
    "jue": 3,
    "jueves": 3,
    "4": 4,
    "fri": 4,
    "friday": 4,
    "vie": 4,
    "viernes": 4,
    "5": 5,
    "sat": 5,
    "saturday": 5,
    "sab": 5,
    "sáb": 5,
    "sabado": 5,
    "sábado": 5,
    "6": 6,
    "sun": 6,
    "sunday": 6,
    "dom": 6,
    "domingo": 6,
}

PLACEHOLDER_RE = re.compile(
    r"^(?:CHANGE_ME(?:[_-][A-Za-z0-9_.-]*)?|YOUR_[A-Za-z0-9_.-]*|REPLACE_ME(?:[_-][A-Za-z0-9_.-]*)?|TU_[A-Za-z0-9_.-]*|EJEMPLO_[A-Za-z0-9_.-]*|<[^>\r\n]+>|\{\{[^}\r\n]+\}\}|example(?:[_-][A-Za-z0-9_.-]*)?)$",
    re.IGNORECASE,
)

ENV_VAR_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")
GRAPH_VERSION_RE = re.compile(r"^v(\d+)\.(\d+)$")
E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")
SAFE_SLUG_SLOT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
HOUR_HHMM_RE = re.compile(r"^(\d{2}):(\d{2})$")
WINDOWS_RESERVED_NAMES: frozenset[str] = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)

_PEM_HEADER_RE = re.compile(r"-----BEGIN [A-Z ]*PRI" + r"VATE KEY-----")

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("meta_access_token", re.compile(r"\bEAA[A-Za-z0-9]{20,}\b")),
    ("openai_like_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("github_pat", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key_block", _PEM_HEADER_RE),
    ("url_basic_auth", re.compile(r"https?://[^/\s:@]+:([^/\s]+)@")),
    ("auth_header_literal", re.compile(r"\b(?:Basic|Bearer)\s+([A-Za-z0-9+/=._-]{12,})", re.IGNORECASE)),
)


@dataclass(frozen=True)
class StudioConfig:
    studio_id: str
    nombre: str
    marca_corta: str
    sitio_web: str
    ciudad: str
    colonia: str
    zona_influencia: str
    direccion: str
    referencia_ubicacion: str
    horario: str
    horarios: dict[str, str]
    timezone: str
    url_reservas: str
    url_horarios: str
    url_blog: str
    whatsapp_e164: str
    whatsapp_url_base: str
    instagram_handle: str
    facebook_page_name: str
    capacidad_bicis: int
    duracion_clase_min: int
    oferta_primera_clase: str
    requisitos_primera_visita: str
    utm_defaults: dict[str, str]
    hashtags_locales: tuple[str, ...]
    palabras_clave_dm: dict[str, dict[str, str]]
    raw: dict[str, Any]


@dataclass(frozen=True)
class CadenceConfig:
    timezone: str
    wp_enabled: bool
    wp_min_interval_days: int
    wp_max_interval_days: int
    wp_target_days_of_week: tuple[int, ...]
    wp_publish_hour_local: str
    wp_default_status: str
    wp_slot: str
    ig_enabled: bool
    ig_daily_slots: dict[str, dict[str, Any]]
    ig_constraints: dict[str, Any]
    fb_enabled: bool
    fb_daily_slots: dict[str, dict[str, Any]]
    fb_constraints: dict[str, Any]
    weekly_kpi_enabled: bool
    weekly_kpi_day: int
    weekly_kpi_hour_local: str
    weekly_kpi_slot: str
    weekly_kpi_template: str
    human_checkpoints: list[dict[str, Any]]
    raw: dict[str, Any]


@dataclass(frozen=True)
class ChannelsConfig:
    allow_live_env: str
    live_required_value: str
    wp_base_url: str
    wp_base_url_env: str
    wp_require_https: bool
    wp_username_env: str
    wp_password_env: str
    wp_default_status: str
    wp_default_status_env: str
    wp_allowed_statuses: tuple[str, ...]
    wp_posts_endpoint: str
    wp_media_endpoint: str
    wp_category_ids: dict[str, int]
    wp_public_media_base_url: str
    meta_graph_api_version: str
    meta_graph_api_version_env: str
    meta_graph_base_url: str
    meta_access_token_env: str
    ig_user_id_env: str
    ig_create_container_endpoint: str
    ig_check_status_endpoint: str
    ig_publish_container_endpoint: str
    fb_page_id_env: str
    fb_feed_endpoint: str
    fb_photos_endpoint: str
    fb_videos_endpoint: str
    fb_schedule_min_minutes: int
    fb_schedule_max_days: int
    env_vars: dict[str, str]
    raw: dict[str, Any]


@dataclass(frozen=True)
class AppConfig:
    studio: StudioConfig
    cadence: CadenceConfig
    channels: ChannelsConfig
    env: dict[str, str]
    config_dir: Path
    resolved_files: dict[str, Path]


def normalize_weekday(value: int | str) -> int:
    """Convierte entero o nombre de día (ES/EN) en índice Python 0=Lunes..6=Domingo."""
    if isinstance(value, bool):
        raise ConfigError(f"Día de la semana inválido: {value!r}")
    if isinstance(value, int):
        if 0 <= value <= 6:
            return value
        raise ConfigError(f"Día de la semana fuera de rango (0..6): {value}")
    key = str(value).strip().lower()
    if key in WEEKDAY_MAP:
        return WEEKDAY_MAP[key]
    raise ConfigError(f"Día de la semana no reconocido: {value!r}")


def is_safe_identifier(value: Any) -> bool:
    """Valida que un slug/slot sea seguro en POSIX y Windows (sin traversal ni nombres reservados)."""
    if not isinstance(value, str) or not value:
        return False
    if not SAFE_SLUG_SLOT_RE.fullmatch(value):
        return False
    stem = value.split(".", 1)[0].upper()
    if stem in WINDOWS_RESERVED_NAMES:
        return False
    return True


def _validate_hhmm(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Campo '{field_name}' debe tener formato HH:MM, recibido: {value!r}")
    cleaned = value.strip()
    match = HOUR_HHMM_RE.fullmatch(cleaned)
    if not match:
        raise ConfigError(f"Campo '{field_name}' debe tener formato HH:MM (00:00..23:59), recibido: '{cleaned}'")
    hh, mm = int(match.group(1)), int(match.group(2))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise ConfigError(f"Campo '{field_name}' fuera de rango (00:00..23:59), recibido: '{cleaned}'")
    return cleaned


def _require_https_url(value: Any, field_name: str, *, strip_trailing_slash: bool = True) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Campo '{field_name}' requerido como URL HTTPS no vacía")
    cleaned = value.strip()
    if strip_trailing_slash:
        cleaned = cleaned.rstrip("/")
    if not cleaned.startswith("https://"):
        raise ConfigError(f"{field_name} debe usar HTTPS ('https://'), recibido: '{cleaned}'")
    parsed = urllib.parse.urlsplit(cleaned)
    if not parsed.netloc:
        raise ConfigError(f"{field_name} debe incluir un dominio HTTPS válido, recibido: '{cleaned}'")
    return cleaned


def is_placeholder_value(value: str | None) -> bool:
    """Indica si un valor de variable de entorno está vacío o es un marcador CHANGE_ME_..."""
    if value is None:
        return True
    cleaned = value.strip()
    if not cleaned:
        return True
    return bool(PLACEHOLDER_RE.match(cleaned))


def parse_dotenv(dotenv_path: Path) -> dict[str, str]:
    """Parsea un archivo .env en Python puro tolerando BOM UTF-8, comentarios y comillas."""
    if not dotenv_path.exists():
        return {}
    try:
        raw_text = dotenv_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"No se pudo leer el archivo .env en '{dotenv_path}': {exc}") from exc

    parsed: dict[str, str] = {}
    for line_no, raw_line in enumerate(raw_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            raise ConfigError(f"Línea inválida en '{dotenv_path}:{line_no}' (falta '=')")
        key, val_part = line.split("=", 1)
        key = key.strip()
        if not key:
            raise ConfigError(f"Clave vacía en '{dotenv_path}:{line_no}'")
        val_raw = val_part.strip()
        value: str | None = None
        if val_raw and val_raw[0] in ('"', "'"):
            quote_char = val_raw[0]
            end_idx = -1
            idx = 1
            while idx < len(val_raw):
                ch = val_raw[idx]
                if quote_char == '"' and ch == "\\":
                    idx += 2
                    continue
                if ch == quote_char:
                    end_idx = idx
                    break
                idx += 1
            if end_idx == -1:
                raise ConfigError(f"Comilla sin cerrar en '{dotenv_path}:{line_no}'")
            trailing = val_raw[end_idx + 1 :].strip()
            if trailing and not trailing.startswith("#"):
                raise ConfigError(f"Caracteres inesperados tras comilla de cierre en '{dotenv_path}:{line_no}'")
            inner = val_raw[1:end_idx]
            if quote_char == '"':
                inner = (
                    inner.replace(r"\\", "\x00")
                    .replace(r"\n", "\n")
                    .replace(r"\r", "\r")
                    .replace(r'\"', '"')
                    .replace("\x00", "\\")
                )
            value = inner
        if value is None:
            # Eliminar comentario en línea no entrecomillado (" # ...")
            comment_match = re.search(r"\s+#", val_raw)
            if comment_match:
                val_raw = val_raw[: comment_match.start()].rstrip()
            value = val_raw
        parsed[key] = value
    return parsed


def resolve_env(dotenv_path: Path | None = None, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """Combina .env (si existe) con variables de entorno del sistema (environ tiene prioridad)."""
    merged: dict[str, str] = {}
    if dotenv_path is not None:
        merged.update(parse_dotenv(dotenv_path))
    source_env = os.environ if environ is None else environ
    for key, val in source_env.items():
        merged[str(key)] = str(val)
    return merged


_SENSITIVE_DICT_KEY_RE = re.compile(r"(?:password|token|secret|api_key|app_password)", re.IGNORECASE)
_SAFE_DICT_KEY_NAMES: frozenset[str] = frozenset(
    {"env_var", "required_value", "dm_keyword", "palabras_clave_dm", "keyword", "auth_type"}
)


def scan_dict_for_embedded_secrets(data: Any, path_prefix: str = "") -> list[str]:
    """Detecta posibles secretos literales o valores no-indireccionados dentro de dicts JSON."""
    findings: list[str] = []
    if isinstance(data, dict):
        for k, v in data.items():
            key_str = str(k)
            key_low = key_str.lower()
            full_path = f"{path_prefix}.{key_str}" if path_prefix else key_str
            if isinstance(v, str):
                is_env_pointer = (
                    key_low.endswith("_env")
                    or key_low == "env_var"
                    or path_prefix.endswith(".env_vars")
                    or path_prefix == "env_vars"
                )
                # Verificar nombres de variables de entorno en campos *_env o env_vars.*
                if is_env_pointer:
                    if not ENV_VAR_NAME_RE.match(v.strip()):
                        findings.append(
                            f"{full_path}: se esperaba nombre de variable de entorno (MAYUSCULAS_GUION_BAJO), encontrado valor sospechoso"
                        )
                elif (
                    key_low not in _SAFE_DICT_KEY_NAMES
                    and _SENSITIVE_DICT_KEY_RE.search(key_low)
                    and v.strip()
                    and not is_placeholder_value(v)
                ):
                    findings.append(f"{full_path}: posible secreto literal en clave sensible '{key_str}'")

                for rule_name, pattern in SECRET_PATTERNS:
                    m = pattern.search(v)
                    if m:
                        if rule_name in {"url_basic_auth", "auth_header_literal"} and m.lastindex and is_placeholder_value(m.group(1)):
                            continue
                        findings.append(f"{full_path}: coincide con patrón de secreto ({rule_name})")
            else:
                findings.extend(scan_dict_for_embedded_secrets(v, full_path))
    elif isinstance(data, list):
        for idx, item in enumerate(data):
            findings.extend(scan_dict_for_embedded_secrets(item, f"{path_prefix}[{idx}]"))
    return findings


def _read_json_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"Archivo de configuración no encontrado: '{path}'")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"No se pudo leer '{path}': {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"JSON malformado en '{path}' (línea {exc.lineno}, col {exc.colno}): {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"La raíz de '{path}' debe ser un objeto JSON")
    return data


def _resolve_config_file(config_dir: Path, candidates: tuple[str, ...]) -> Path:
    for name in candidates:
        candidate = config_dir / name
        if candidate.exists():
            return candidate
    raise ConfigError(
        f"Ningún archivo de configuración encontrado en '{config_dir}' entre: {', '.join(candidates)}"
    )


def _require_non_empty_str(obj: Mapping[str, Any], key: str, ctx: str) -> str:
    val = obj.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ConfigError(f"Campo '{ctx}.{key}' requerido como cadena no vacía")
    return val.strip()


def _require_int(
    obj: Mapping[str, Any],
    key: str,
    default: int,
    ctx: str,
    *,
    min_value: int | None = None,
) -> int:
    val = obj.get(key)
    if val is None:
        return default
    if isinstance(val, bool) or not isinstance(val, int):
        raise ConfigError(f"Campo '{ctx}.{key}' debe ser entero, recibido: {val!r}")
    if min_value is not None and val < min_value:
        raise ConfigError(f"Campo '{ctx}.{key}' debe ser >= {min_value}, recibido: {val}")
    return val


def _parse_studio(data: dict[str, Any]) -> StudioConfig:
    nombre = _require_non_empty_str(data, "nombre", "studio")
    ciudad = _require_non_empty_str(data, "ciudad", "studio")
    colonia = _require_non_empty_str(data, "colonia", "studio")
    direccion = _require_non_empty_str(data, "direccion", "studio")
    url_reservas = _require_https_url(
        _require_non_empty_str(data, "url_reservas", "studio"),
        "studio.url_reservas",
        strip_trailing_slash=False,
    )

    whatsapp_e164 = _require_non_empty_str(data, "whatsapp_e164", "studio")
    if not E164_RE.match(whatsapp_e164):
        raise ConfigError(f"studio.whatsapp_e164 inválido (formato E.164 esperado): '{whatsapp_e164}'")

    horarios_raw = data.get("horarios")
    horario_flat = data.get("horario")
    horarios: dict[str, str] = {}
    if isinstance(horarios_raw, dict):
        for k, v in horarios_raw.items():
            horarios[str(k)] = str(v)
        horario_summary = str(horarios.get("resumen") or next(iter(horarios.values()), "")).strip()
    elif isinstance(horario_flat, str) and horario_flat.strip():
        horario_summary = horario_flat.strip()
        horarios = {
            "lunes_a_viernes": horario_summary,
            "sabado": horario_summary,
            "domingo": horario_summary,
            "resumen": horario_summary,
        }
    else:
        raise ConfigError("studio debe incluir 'horarios' (objeto) o 'horario' (texto)")

    sitio_web = _require_https_url(
        data.get("sitio_web") if data.get("sitio_web") is not None else "https://clubspinning.online",
        "studio.sitio_web",
    )

    utm_raw = data.get("utm_defaults")
    if not isinstance(utm_raw, dict) or not utm_raw:
        raise ConfigError("studio.utm_defaults debe ser un objeto no vacío")
    utm_defaults = {str(k): str(v) for k, v in utm_raw.items()}

    hashtags_raw = data.get("hashtags_locales")
    if not isinstance(hashtags_raw, list) or not hashtags_raw:
        raise ConfigError("studio.hashtags_locales debe ser una lista no vacía")
    hashtags_locales = tuple(str(h).strip() for h in hashtags_raw if str(h).strip())

    dm_raw = data.get("palabras_clave_dm")
    palabras_clave_dm: dict[str, dict[str, str]] = {}
    if isinstance(dm_raw, dict) and dm_raw:
        for k, v in dm_raw.items():
            kw = str(k).strip().upper()
            if isinstance(v, dict):
                palabras_clave_dm[kw] = {str(sk): str(sv) for sk, sv in v.items()}
            else:
                palabras_clave_dm[kw] = {
                    "keyword": kw,
                    "intent": str(v),
                    "respuesta_corta": str(v),
                    "cta_siguiente_paso": "Confirma tu horario por este medio.",
                }
    elif isinstance(dm_raw, list) and dm_raw:
        for item in dm_raw:
            kw = str(item).strip().upper()
            palabras_clave_dm[kw] = {
                "keyword": kw,
                "intent": f"Consulta {kw}",
                "respuesta_corta": f"Gracias por escribir {kw}. Te atendemos en {nombre}.",
                "cta_siguiente_paso": "Indícanos tu horario favorito.",
            }
    else:
        raise ConfigError("studio.palabras_clave_dm debe ser un objeto o lista no vacía")

    digits_only = re.sub(r"\D", "", whatsapp_e164)
    whatsapp_url_raw = data.get("whatsapp_url_base")
    whatsapp_url_base = _require_https_url(
        whatsapp_url_raw if whatsapp_url_raw is not None else f"https://wa.me/{digits_only}",
        "studio.whatsapp_url_base",
        strip_trailing_slash=False,
    )
    url_horarios_raw = data.get("url_horarios")
    url_horarios = _require_https_url(
        url_horarios_raw if url_horarios_raw is not None else f"{sitio_web}/horarios",
        "studio.url_horarios",
        strip_trailing_slash=False,
    )
    url_blog_raw = data.get("url_blog")
    url_blog = _require_https_url(
        url_blog_raw if url_blog_raw is not None else f"{sitio_web}/blog",
        "studio.url_blog",
        strip_trailing_slash=False,
    )

    return StudioConfig(
        studio_id=str(data.get("studio_id") or "club-spinning"),
        nombre=nombre,
        marca_corta=str(data.get("marca_corta") or nombre),
        sitio_web=sitio_web,
        ciudad=ciudad,
        colonia=colonia,
        zona_influencia=str(data.get("zona_influencia") or f"{colonia}, {ciudad}"),
        direccion=direccion,
        referencia_ubicacion=str(data.get("referencia_ubicacion") or direccion),
        horario=horario_summary,
        horarios=horarios,
        timezone=str(data.get("timezone") or "America/Mexico_City"),
        url_reservas=url_reservas,
        url_horarios=url_horarios,
        url_blog=url_blog,
        whatsapp_e164=whatsapp_e164,
        whatsapp_url_base=whatsapp_url_base,
        instagram_handle=str(data.get("instagram_handle") or "@clubspinning.online"),
        facebook_page_name=str(data.get("facebook_page_name") or nombre),
        capacidad_bicis=_require_int(data, "capacidad_bicis", 24, "studio", min_value=1),
        duracion_clase_min=_require_int(data, "duracion_clase_min", 45, "studio", min_value=1),
        oferta_primera_clase=str(
            data.get("oferta_primera_clase")
            or "Primera rodada de prueba presencial con ajuste de bici y préstamo de tenis SPD"
        ),
        requisitos_primera_visita=str(
            data.get("requisitos_primera_visita")
            or "Llega 15 minutos antes para ajustar tu bicicleta; trae ropa cómoda y agua."
        ),
        utm_defaults=utm_defaults,
        hashtags_locales=hashtags_locales,
        palabras_clave_dm=palabras_clave_dm,
        raw=data,
    )


def _parse_cadence(data: dict[str, Any]) -> CadenceConfig:
    wp = data.get("wordpress")
    if not isinstance(wp, dict):
        raise ConfigError("cadence.wordpress debe ser un objeto")
    wp_min = wp.get("wp_min_interval_days")
    wp_max = wp.get("wp_max_interval_days")
    if not isinstance(wp_min, int) or isinstance(wp_min, bool) or wp_min < 1:
        raise ConfigError("cadence.wordpress.wp_min_interval_days debe ser entero >= 1")
    if not isinstance(wp_max, int) or isinstance(wp_max, bool) or wp_max < wp_min:
        raise ConfigError("cadence.wordpress.wp_max_interval_days debe ser entero >= wp_min_interval_days")

    target_days_raw = wp.get("target_days_of_week") or []
    if not isinstance(target_days_raw, list):
        raise ConfigError("cadence.wordpress.target_days_of_week debe ser una lista")
    target_days = tuple(normalize_weekday(d) for d in target_days_raw)

    ig = data.get("instagram")
    fb = data.get("facebook")
    if not isinstance(ig, dict) or not isinstance(ig.get("daily_slots"), dict):
        raise ConfigError("cadence.instagram.daily_slots debe ser un objeto")
    if not isinstance(fb, dict) or not isinstance(fb.get("daily_slots"), dict):
        raise ConfigError("cadence.facebook.daily_slots debe ser un objeto")

    kpi = data.get("weekly_kpi") or {}
    if not isinstance(kpi, dict):
        raise ConfigError("cadence.weekly_kpi debe ser un objeto")
    kpi_day = normalize_weekday(kpi.get("day_of_week", "sunday"))

    checkpoints = data.get("human_checkpoints") or []
    if not isinstance(checkpoints, list):
        raise ConfigError("cadence.human_checkpoints debe ser una lista")

    ig_slots_raw = ig["daily_slots"]
    for slot_name, slot_val in ig_slots_raw.items():
        if not is_safe_identifier(slot_name):
            raise ConfigError(
                f"cadence.instagram.daily_slots contiene nombre de slot inválido: {slot_name!r}"
            )
        if not isinstance(slot_val, dict):
            raise ConfigError(f"cadence.instagram.daily_slots.{slot_name} debe ser un objeto")
        if "publish_hour_local" in slot_val and slot_val["publish_hour_local"] is not None:
            _validate_hhmm(
                slot_val["publish_hour_local"],
                f"cadence.instagram.daily_slots.{slot_name}.publish_hour_local",
            )
    fb_slots_raw = fb["daily_slots"]
    for slot_name, slot_val in fb_slots_raw.items():
        if not is_safe_identifier(slot_name):
            raise ConfigError(
                f"cadence.facebook.daily_slots contiene nombre de slot inválido: {slot_name!r}"
            )
        if not isinstance(slot_val, dict):
            raise ConfigError(f"cadence.facebook.daily_slots.{slot_name} debe ser un objeto")
        if "publish_hour_local" in slot_val and slot_val["publish_hour_local"] is not None:
            _validate_hhmm(
                slot_val["publish_hour_local"],
                f"cadence.facebook.daily_slots.{slot_name}.publish_hour_local",
            )
    ig_constraints_raw = ig.get("constraints")
    if ig_constraints_raw is not None and not isinstance(ig_constraints_raw, dict):
        raise ConfigError("cadence.instagram.constraints debe ser un objeto")
    fb_constraints_raw = fb.get("constraints")
    if fb_constraints_raw is not None and not isinstance(fb_constraints_raw, dict):
        raise ConfigError("cadence.facebook.constraints debe ser un objeto")

    wp_publish_hour = (
        _validate_hhmm(wp["publish_hour_local"], "cadence.wordpress.publish_hour_local")
        if "publish_hour_local" in wp and wp["publish_hour_local"] is not None
        else "07:30"
    )
    wp_slot = wp.get("slot") if "slot" in wp and wp["slot"] is not None else "articulo_principal"
    if not is_safe_identifier(wp_slot):
        raise ConfigError(f"cadence.wordpress.slot inválido: {wp_slot!r}")

    kpi_hour = (
        _validate_hhmm(kpi["run_hour_local"], "cadence.weekly_kpi.run_hour_local")
        if "run_hour_local" in kpi and kpi["run_hour_local"] is not None
        else "20:00"
    )
    kpi_slot = kpi.get("slot") if "slot" in kpi and kpi["slot"] is not None else "reporte_semanal"
    if not is_safe_identifier(kpi_slot):
        raise ConfigError(f"cadence.weekly_kpi.slot inválido: {kpi_slot!r}")

    return CadenceConfig(
        timezone=str(data.get("timezone") or "America/Mexico_City"),
        wp_enabled=bool(wp.get("enabled", True)),
        wp_min_interval_days=wp_min,
        wp_max_interval_days=wp_max,
        wp_target_days_of_week=target_days,
        wp_publish_hour_local=wp_publish_hour,
        wp_default_status=str(wp.get("default_status") or "draft"),
        wp_slot=wp_slot,
        ig_enabled=bool(ig.get("enabled", True)),
        ig_daily_slots={str(k): dict(v) for k, v in ig_slots_raw.items()},
        ig_constraints=dict(ig_constraints_raw or {}),
        fb_enabled=bool(fb.get("enabled", True)),
        fb_daily_slots={str(k): dict(v) for k, v in fb_slots_raw.items()},
        fb_constraints=dict(fb_constraints_raw or {}),
        weekly_kpi_enabled=bool(kpi.get("enabled", True)),
        weekly_kpi_day=kpi_day,
        weekly_kpi_hour_local=kpi_hour,
        weekly_kpi_slot=kpi_slot,
        weekly_kpi_template=str(kpi.get("template") or "prompts/prompt_reporte_semanal.md"),
        human_checkpoints=[c for c in checkpoints if isinstance(c, dict)],
        raw=data,
    )


def _parse_channels(data: dict[str, Any]) -> ChannelsConfig:
    guard_raw = data.get("live_publish_guard")
    if guard_raw is not None and not isinstance(guard_raw, dict):
        raise ConfigError("channels.live_publish_guard debe ser un objeto")
    guard = guard_raw or {}
    wp = data.get("wordpress")
    meta = data.get("meta")
    if not isinstance(wp, dict):
        raise ConfigError("channels.wordpress debe ser un objeto")
    if not isinstance(meta, dict):
        raise ConfigError("channels.meta debe ser un objeto")

    wp_base_url = _require_https_url(
        _require_non_empty_str(wp, "base_url", "channels.wordpress"),
        "channels.wordpress.base_url",
    )

    wp_endpoints = wp.get("endpoints")
    if not isinstance(wp_endpoints, dict):
        raise ConfigError("channels.wordpress.endpoints debe ser un objeto")
    wp_posts_ep = _require_non_empty_str(wp_endpoints, "posts", "channels.wordpress.endpoints")
    wp_media_ep = _require_non_empty_str(wp_endpoints, "media", "channels.wordpress.endpoints")

    graph_ver = _require_non_empty_str(meta, "graph_api_version", "channels.meta")
    ver_match = GRAPH_VERSION_RE.match(graph_ver)
    if not ver_match:
        raise ConfigError(f"channels.meta.graph_api_version inválida (esperado vXX.Y): '{graph_ver}'")
    major, minor = int(ver_match.group(1)), int(ver_match.group(2))
    if (major, minor) < (22, 0):
        raise ConfigError(
            f"channels.meta.graph_api_version '{graph_ver}' es obsoleta; se requiere >= v22.0"
        )

    meta_base_url = _require_https_url(
        meta.get("graph_base_url") if meta.get("graph_base_url") is not None else "https://graph.facebook.com",
        "channels.meta.graph_base_url",
    )

    ig = meta.get("instagram")
    fb = meta.get("facebook")
    if not isinstance(ig, dict) or not isinstance(ig.get("endpoints"), dict):
        raise ConfigError("channels.meta.instagram.endpoints debe ser un objeto")
    if not isinstance(fb, dict) or not isinstance(fb.get("endpoints"), dict):
        raise ConfigError("channels.meta.facebook.endpoints debe ser un objeto")

    allow_live_env = str(guard.get("allow_live_env") or "ALLOW_LIVE_PUBLISH")
    wp_base_url_env = str(wp.get("base_url_env") or "WP_BASE_URL")
    wp_username_env = str(wp.get("username_env") or "WP_USERNAME")
    wp_password_env = str(wp.get("password_env") or "WP_APP_PASSWORD")
    wp_status_env = str(wp.get("default_post_status_env") or "WP_DEFAULT_STATUS")
    graph_ver_env = str(meta.get("graph_api_version_env") or "META_GRAPH_API_VERSION")
    meta_token_env = str(meta.get("access_token_env") or "META_ACCESS_TOKEN")
    ig_user_id_env = str(ig.get("ig_user_id_env") or "META_IG_USER_ID")
    fb_page_id_env = str(fb.get("page_id_env") or "META_PAGE_ID")

    env_vars = {
        "allow_live": allow_live_env,
        "wp_base_url": wp_base_url_env,
        "wp_username": wp_username_env,
        "wp_app_password": wp_password_env,
        "wp_default_status": wp_status_env,
        "meta_graph_api_version": graph_ver_env,
        "meta_access_token": meta_token_env,
        "meta_ig_user_id": ig_user_id_env,
        "meta_page_id": fb_page_id_env,
    }
    for env_key, env_name in env_vars.items():
        if not ENV_VAR_NAME_RE.match(env_name):
            raise SecretInConfigError(
                f"channels env var '{env_key}' contiene valor no permitido como nombre de env var: '{env_name}'"
            )

    cat_ids_raw = wp.get("category_ids")
    if cat_ids_raw is not None and not isinstance(cat_ids_raw, dict):
        raise ConfigError("channels.wordpress.category_ids debe ser un objeto")
    cat_ids: dict[str, int] = {}
    for k, v in (cat_ids_raw or {}).items():
        if isinstance(v, bool) or not isinstance(v, int):
            raise ConfigError(f"channels.wordpress.category_ids.{k} debe ser entero, recibido: {v!r}")
        cat_ids[str(k)] = v

    allowed_statuses_raw = wp.get("allowed_post_statuses")
    if allowed_statuses_raw is not None and not isinstance(allowed_statuses_raw, list):
        raise ConfigError("channels.wordpress.allowed_post_statuses debe ser una lista")

    wp_public_media_raw = wp.get("public_media_base_url")
    wp_public_media_base_url = _require_https_url(
        wp_public_media_raw if wp_public_media_raw is not None else f"{wp_base_url}/wp-content/uploads",
        "channels.wordpress.public_media_base_url",
    )

    return ChannelsConfig(
        allow_live_env=allow_live_env,
        live_required_value=str(guard.get("required_value") or "true"),
        wp_base_url=wp_base_url,
        wp_base_url_env=wp_base_url_env,
        wp_require_https=bool(wp.get("require_https", True)),
        wp_username_env=wp_username_env,
        wp_password_env=wp_password_env,
        wp_default_status=str(wp.get("default_post_status") or "draft"),
        wp_default_status_env=wp_status_env,
        wp_allowed_statuses=tuple(
            str(s) for s in (allowed_statuses_raw or ["draft", "future", "publish", "pending", "private"])
        ),
        wp_posts_endpoint=wp_posts_ep,
        wp_media_endpoint=wp_media_ep,
        wp_category_ids=cat_ids,
        wp_public_media_base_url=wp_public_media_base_url,
        meta_graph_api_version=graph_ver,
        meta_graph_api_version_env=graph_ver_env,
        meta_graph_base_url=meta_base_url,
        meta_access_token_env=meta_token_env,
        ig_user_id_env=ig_user_id_env,
        ig_create_container_endpoint=_require_non_empty_str(ig["endpoints"], "create_container", "channels.meta.instagram.endpoints"),
        ig_check_status_endpoint=_require_non_empty_str(ig["endpoints"], "check_status", "channels.meta.instagram.endpoints"),
        ig_publish_container_endpoint=_require_non_empty_str(ig["endpoints"], "publish_container", "channels.meta.instagram.endpoints"),
        fb_page_id_env=fb_page_id_env,
        fb_feed_endpoint=_require_non_empty_str(fb["endpoints"], "feed", "channels.meta.facebook.endpoints"),
        fb_photos_endpoint=_require_non_empty_str(fb["endpoints"], "photos", "channels.meta.facebook.endpoints"),
        fb_videos_endpoint=_require_non_empty_str(fb["endpoints"], "videos", "channels.meta.facebook.endpoints"),
        fb_schedule_min_minutes=_require_int(fb, "schedule_min_minutes", 10, "channels.meta.facebook", min_value=1),
        fb_schedule_max_days=_require_int(fb, "schedule_max_days", 30, "channels.meta.facebook", min_value=1),
        env_vars=env_vars,
        raw=data,
    )


def load_config(
    config_dir: Path,
    dotenv_path: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> AppConfig:
    """Carga, valida y combina studio, cadence, channels y variables de entorno."""
    cfg_dir = Path(config_dir)
    if not cfg_dir.exists() or not cfg_dir.is_dir():
        raise ConfigError(f"El directorio de configuración no existe: '{cfg_dir}'")

    studio_path = _resolve_config_file(cfg_dir, ("studio.local.json", "studio.json", "studio.example.json"))
    cadence_path = _resolve_config_file(cfg_dir, ("cadence.json",))
    channels_path = _resolve_config_file(cfg_dir, ("channels.local.json", "channels.json", "channels.example.json"))

    studio_data = _read_json_file(studio_path)
    cadence_data = _read_json_file(cadence_path)
    channels_data = _read_json_file(channels_path)

    for label, payload in (("studio", studio_data), ("cadence", cadence_data), ("channels", channels_data)):
        secret_hits = scan_dict_for_embedded_secrets(payload, label)
        if secret_hits:
            raise SecretInConfigError("Secretos detectados en configuración: " + "; ".join(secret_hits))

    studio = _parse_studio(studio_data)
    cadence = _parse_cadence(cadence_data)
    channels = _parse_channels(channels_data)

    resolved_dotenv = dotenv_path if dotenv_path is not None else (cfg_dir.parent / ".env")
    env = resolve_env(resolved_dotenv, environ=environ)

    return AppConfig(
        studio=studio,
        cadence=cadence,
        channels=channels,
        env=env,
        config_dir=cfg_dir,
        resolved_files={"studio": studio_path, "cadence": cadence_path, "channels": channels_path},
    )


__all__ = [
    "AppConfig",
    "CadenceConfig",
    "ChannelsConfig",
    "ConfigError",
    "ENV_VAR_NAME_RE",
    "SecretInConfigError",
    "StudioConfig",
    "WINDOWS_RESERVED_NAMES",
    "is_placeholder_value",
    "is_safe_identifier",
    "load_config",
    "normalize_weekday",
    "parse_dotenv",
    "resolve_env",
    "scan_dict_for_embedded_secrets",
]
