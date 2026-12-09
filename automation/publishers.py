"""Publicadores Dry-Run y Live (protegido) con redacción estricta de secretos (stdlib-only)."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Iterable, Mapping, Protocol
import urllib.error
import urllib.parse
import urllib.request

from automation import AutomationError
from automation.cadence_engine import atomic_write_text
from automation.config_loader import (
    AppConfig,
    WINDOWS_RESERVED_NAMES,
    is_placeholder_value,
    is_safe_identifier,
)
from automation.content_generator import Deliverable
from automation.site_builder import SiteBuildResult, build_article_into_site


class PublishError(AutomationError, RuntimeError):
    """Error durante el proceso de publicación o preparación de artefactos."""


class LiveGuardError(PublishError):
    """Bloqueo de seguridad: no se cumplen las condiciones para publicación --live."""


SENSITIVE_KEY_RE = re.compile(
    r"(password|token|secret|authorization|api_key|app_password)",
    re.IGNORECASE,
)

SENSITIVE_VALUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bEAA[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:Basic|Bearer)\s+[A-Za-z0-9+/=._-]{8,}", re.IGNORECASE),
    re.compile(r"https?://[^/\s:@]+:[^/\s]+@"),
)


def redact_text(text: str, known_secrets: Iterable[str] = ()) -> str:
    """Reemplaza patrones sensibles y secretos conocidos en texto plano."""
    result = text
    for secret in known_secrets:
        if secret and not is_placeholder_value(secret) and len(secret) >= 4:
            result = result.replace(secret, "***REDACTED***")
    for pattern in SENSITIVE_VALUE_PATTERNS:
        result = pattern.sub("***REDACTED***", result)
    return result


def redact_data(obj: Any, known_secrets: Iterable[str] = ()) -> Any:
    """Clona profundamente dicts/listas ocultando claves y valores sensibles."""
    secret_list = [s for s in known_secrets if s and not is_placeholder_value(s)]
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            key_str = str(k)
            if SENSITIVE_KEY_RE.search(key_str) and v is not None:
                cleaned[key_str] = "***REDACTED***"
            else:
                cleaned[key_str] = redact_data(v, secret_list)
        return cleaned
    if isinstance(obj, list):
        return [redact_data(item, secret_list) for item in obj]
    if isinstance(obj, str):
        return redact_text(obj, secret_list)
    return obj


def collect_known_secrets(config: AppConfig) -> list[str]:
    """Extrae valores de credenciales activas desde AppConfig.env para asegurar su redacción."""
    keys = (
        config.channels.wp_password_env,
        config.channels.meta_access_token_env,
    )
    secrets: list[str] = []
    for k in keys:
        val = config.env.get(k)
        if val and not is_placeholder_value(val):
            secrets.append(val)
    return secrets


@dataclass(frozen=True)
class PublishContext:
    config: AppConfig
    out_dir: Path
    run_date: str
    live: bool = False
    allow_live_wp_publish: bool = False


@dataclass(frozen=True)
class PublishResult:
    idempotency_key: str
    mode: str
    channel: str
    slot: str
    success: bool
    remote_id: str | None
    simulated_requests: list[dict[str, Any]]
    artifact_paths: list[Path]
    audit_log_path: Path
    error: str | None = None


class Publisher(Protocol):
    def publish(self, deliverable: Deliverable, ctx: PublishContext) -> PublishResult:
        ...


def _safe_filename(key: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(key))
    cleaned = re.sub(r"\.{2,}", "_", cleaned).lstrip(". ")
    if not cleaned:
        return "artifact"
    stem = cleaned.split(".", 1)[0].upper()
    if stem in WINDOWS_RESERVED_NAMES:
        cleaned = f"f_{cleaned}"
    return cleaned


def _ensure_within_dir(target: Path, base_dir_resolved: Path) -> Path:
    resolved_target = target.resolve()
    if not resolved_target.is_relative_to(base_dir_resolved):
        raise ValueError(f"Ruta de salida fuera del directorio permitido: '{target}'")
    return target


def _deterministic_id(seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
    return str(int(digest, 16))[:10]


def _build_requests_spec(deliverable: Deliverable, ctx: PublishContext, *, redact: bool) -> list[dict[str, Any]]:
    ch = ctx.config.channels
    env = ctx.config.env
    requests_spec: list[dict[str, Any]] = []

    if deliverable.channel == "wp":
        base_url = ch.wp_base_url.rstrip("/")
        yyyy, mm, _ = ctx.run_date.split("-")
        media_filename = deliverable.api_payload.get("media_filename") or f"{deliverable.slug}-infografia.svg"
        media_id = int(_deterministic_id(f"media:{deliverable.task.idempotency_key}")) % 90000 + 1000
        media_url = f"{base_url}{ch.wp_media_endpoint}"
        requests_spec.append(
            {
                "step": "wp_upload_media",
                "method": "POST",
                "url": media_url,
                "headers": {
                    "Authorization": "Basic ***REDACTED***",
                    "Content-Disposition": f'attachment; filename="{media_filename}"',
                    "Content-Type": "image/svg+xml" if media_filename.endswith(".svg") else "image/jpeg",
                },
                "body_preview": {
                    "filename": media_filename,
                    "alt_text": deliverable.title,
                    "simulated_source_url": f"{ch.wp_public_media_base_url}/{yyyy}/{mm}/{media_filename}",
                    "simulated_media_id": media_id,
                },
            }
        )
        post_url = f"{base_url}{ch.wp_posts_endpoint}"
        wp_body = {
            "title": deliverable.api_payload["title"],
            "slug": deliverable.api_payload["slug"],
            "status": deliverable.api_payload["status"],
            "excerpt": deliverable.api_payload["excerpt"],
            "content": deliverable.api_payload["content"],
            "featured_media": media_id,
            "categories": deliverable.api_payload["categories"],
            "tags": deliverable.api_payload["tags"],
        }
        if wp_body["status"] == "future" and deliverable.api_payload.get("date_gmt"):
            wp_body["date_gmt"] = deliverable.api_payload["date_gmt"]
        requests_spec.append(
            {
                "step": "wp_create_post",
                "method": "POST",
                "url": post_url,
                "headers": {
                    "Authorization": "Basic ***REDACTED***",
                    "Content-Type": "application/json",
                },
                "body": wp_body,
            }
        )

    elif deliverable.channel == "ig":
        ver = ch.meta_graph_api_version
        ig_uid = env.get(ch.ig_user_id_env) or "{ig-user-id}"
        if is_placeholder_value(ig_uid):
            ig_uid = "CHANGE_ME_IG_USER_ID"
        base_graph = ch.meta_graph_base_url.rstrip("/")

        create_ep = ch.ig_create_container_endpoint.format(version=ver, ig_user_id=ig_uid)
        pub_ep = ch.ig_publish_container_endpoint.format(version=ver, ig_user_id=ig_uid)
        media_type = deliverable.api_payload["media_type"]

        if media_type == "CAROUSEL":
            child_ids: list[str] = []
            for idx, child in enumerate(deliverable.api_payload["children"], start=1):
                cid = f"1790000{idx:02d}{_deterministic_id(deliverable.task.idempotency_key)[:6]}"
                child_ids.append(cid)
                requests_spec.append(
                    {
                        "step": f"ig_carousel_child_{idx}",
                        "method": "POST",
                        "url": f"{base_graph}{create_ep}",
                        "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                        "body": child,
                        "simulated_container_id": cid,
                    }
                )
            parent_cid = f"179999{_deterministic_id('parent:' + deliverable.task.idempotency_key)[:8]}"
            requests_spec.append(
                {
                    "step": "ig_create_carousel_container",
                    "method": "POST",
                    "url": f"{base_graph}{create_ep}",
                    "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                    "body": {
                        "media_type": "CAROUSEL",
                        "children": child_ids,
                        "caption": deliverable.api_payload["caption"],
                    },
                    "simulated_container_id": parent_cid,
                }
            )
        else:
            parent_cid = f"179888{_deterministic_id('single:' + deliverable.task.idempotency_key)[:8]}"
            requests_spec.append(
                {
                    "step": "ig_create_media_container",
                    "method": "POST",
                    "url": f"{base_graph}{create_ep}",
                    "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                    "body": deliverable.api_payload,
                    "simulated_container_id": parent_cid,
                }
            )

        status_ep = ch.ig_check_status_endpoint.format(version=ver, container_id=parent_cid)
        requests_spec.append(
            {
                "step": "ig_poll_container_status",
                "method": "GET",
                "url": f"{base_graph}{status_ep}",
                "headers": {"Authorization": "Bearer ***REDACTED***"},
                "simulated_response": {"id": parent_cid, "status_code": "FINISHED"},
            }
        )
        requests_spec.append(
            {
                "step": "ig_publish_media",
                "method": "POST",
                "url": f"{base_graph}{pub_ep}",
                "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                "body": {"creation_id": parent_cid},
            }
        )

    elif deliverable.channel == "fb":
        ver = ch.meta_graph_api_version
        page_id = env.get(ch.fb_page_id_env) or "{page-id}"
        if is_placeholder_value(page_id):
            page_id = "CHANGE_ME_PAGE_ID"
        base_graph = ch.meta_graph_base_url.rstrip("/")
        ep_key = deliverable.api_payload.get("endpoint", "feed")
        ep_map = {
            "feed": ch.fb_feed_endpoint,
            "photos": ch.fb_photos_endpoint,
            "videos": ch.fb_videos_endpoint,
        }
        fb_ep = ep_map[ep_key].format(version=ver, page_id=page_id)
        body = {k: v for k, v in deliverable.api_payload.items() if k != "endpoint"}
        requests_spec.append(
            {
                "step": f"fb_publish_{ep_key}",
                "method": "POST",
                "url": f"{base_graph}{fb_ep}",
                "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                "body": body,
            }
        )

    if redact:
        return redact_data(requests_spec, collect_known_secrets(ctx.config))
    return requests_spec


def _write_artifacts_and_audit(
    deliverable: Deliverable,
    ctx: PublishContext,
    *,
    mode: str,
    remote_id: str,
    requests_spec: list[dict[str, Any]],
) -> tuple[list[Path], Path]:
    for id_label, id_val in (
        ("channel", deliverable.channel),
        ("slot", deliverable.slot),
        ("slug", deliverable.slug),
    ):
        if not is_safe_identifier(id_val):
            raise ValueError(f"Identificador '{id_label}' inseguro para nombre de archivo: {id_val!r}")

    out_root = Path(ctx.out_dir)
    out_root_resolved = out_root.resolve()
    day_dir = out_root / ctx.run_date
    _ensure_within_dir(day_dir, out_root_resolved)
    payloads_dir = day_dir / "payloads"
    day_dir.mkdir(parents=True, exist_ok=True)
    payloads_dir.mkdir(parents=True, exist_ok=True)
    day_dir_resolved = day_dir.resolve()
    payloads_dir_resolved = payloads_dir.resolve()

    safe_channel = _safe_filename(deliverable.channel)
    safe_slot = _safe_filename(deliverable.slot)
    safe_slug = _safe_filename(deliverable.slug)

    written: list[Path] = []
    md_path = _ensure_within_dir(day_dir / f"{safe_channel}_{safe_slot}_{safe_slug}.md", day_dir_resolved)
    atomic_write_text(md_path, deliverable.preview_markdown, encoding="utf-8")
    written.append(md_path)

    if deliverable.html_body is not None:
        html_path = _ensure_within_dir(day_dir / f"{safe_slug}.html", day_dir_resolved)
        atomic_write_text(html_path, deliverable.html_body, encoding="utf-8")
        written.append(html_path)

    if deliverable.svg_infographic is not None:
        svg_path = _ensure_within_dir(day_dir / f"{safe_slug}_infografia.svg", day_dir_resolved)
        atomic_write_text(svg_path, deliverable.svg_infographic, encoding="utf-8")
        written.append(svg_path)

    known_secrets = collect_known_secrets(ctx.config)
    redacted_requests = redact_data(requests_spec, known_secrets)
    payload_file = _ensure_within_dir(
        payloads_dir / f"{_safe_filename(deliverable.task.idempotency_key)}.json",
        payloads_dir_resolved,
    )
    payload_doc = {
        "idempotency_key": deliverable.task.idempotency_key,
        "mode": mode,
        "run_date": ctx.run_date,
        "channel": deliverable.channel,
        "slot": deliverable.slot,
        "slug": deliverable.slug,
        "remote_id": remote_id,
        "utm_url": deliverable.utm_url,
        "content_hash": deliverable.content_hash,
        "requests": redacted_requests,
    }
    atomic_write_text(
        payload_file,
        json.dumps(payload_doc, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    written.append(payload_file)

    audit_path = Path(ctx.out_dir) / "audit.jsonl"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_entry = redact_data(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "mode": mode,
            "idempotency_key": deliverable.task.idempotency_key,
            "channel": deliverable.channel,
            "slot": deliverable.slot,
            "topic_id": deliverable.task.topic_id,
            "slug": deliverable.slug,
            "remote_id": remote_id,
            "content_hash": deliverable.content_hash,
            "artifacts": [str(p) for p in written],
        },
        known_secrets,
    )
    with audit_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(audit_entry, ensure_ascii=False) + "\n")

    return written, audit_path


class DryRunPublisher:
    """Publicador seguro por defecto: cero llamadas de red, genera artefactos y payloads simulados."""

    def publish(self, deliverable: Deliverable, ctx: PublishContext) -> PublishResult:
        requests_spec = _build_requests_spec(deliverable, ctx, redact=True)
        remote_id = f"dryrun-{deliverable.channel}-{_deterministic_id(deliverable.task.idempotency_key)}"
        artifacts, audit_path = _write_artifacts_and_audit(
            deliverable,
            ctx,
            mode="dry_run",
            remote_id=remote_id,
            requests_spec=requests_spec,
        )
        return PublishResult(
            idempotency_key=deliverable.task.idempotency_key,
            mode="dry_run",
            channel=deliverable.channel,
            slot=deliverable.slot,
            success=True,
            remote_id=remote_id,
            simulated_requests=requests_spec,
            artifact_paths=artifacts,
            audit_log_path=audit_path,
        )


def verify_live_guard(deliverable: Deliverable, ctx: PublishContext) -> None:
    """Verifica las 4 compuertas de seguridad obligatorias antes de permitir tráfico de red --live."""
    if not ctx.live:
        raise LiveGuardError("Publicación live bloqueada: se requiere bandera explícita --live")

    ch = ctx.config.channels
    env = ctx.config.env
    allow_val = env.get(ch.allow_live_env, "").strip().lower()
    if allow_val != ch.live_required_value.lower():
        raise LiveGuardError(
            f"Publicación live bloqueada: {ch.allow_live_env} debe ser '{ch.live_required_value}' (actual: '{allow_val or 'no definido'}')"
        )

    wp_base = (env.get(ch.wp_base_url_env) or ch.wp_base_url).strip()
    if not wp_base.startswith("https://"):
        raise LiveGuardError(
            f"Publicación live bloqueada: {ch.wp_base_url_env} debe usar HTTPS ('https://'), actual: '{redact_text(wp_base)}'"
        )
    parsed_wp = urllib.parse.urlsplit(wp_base)
    if (
        not parsed_wp.netloc
        or parsed_wp.username is not None
        or parsed_wp.password is not None
        or "@" in parsed_wp.netloc
    ):
        raise LiveGuardError(
            f"Publicación live bloqueada: {ch.wp_base_url_env} no debe incluir credenciales user:pass@ en la URL: '{redact_text(wp_base)}'"
        )

    required_env_vars: list[str] = []
    if deliverable.channel == "wp":
        required_env_vars = [ch.wp_username_env, ch.wp_password_env]
    elif deliverable.channel == "ig":
        required_env_vars = [ch.ig_user_id_env, ch.meta_access_token_env]
    elif deliverable.channel == "fb":
        required_env_vars = [ch.fb_page_id_env, ch.meta_access_token_env]

    missing_or_placeholder = [
        var_name for var_name in required_env_vars if is_placeholder_value(env.get(var_name))
    ]
    if missing_or_placeholder:
        raise LiveGuardError(
            "Publicación live bloqueada: faltan credenciales reales o siguen como placeholder en: "
            + ", ".join(missing_or_placeholder)
        )


class LivePublisher:
    """Publicador real HTTPS vía urllib.request protegido por verify_live_guard."""

    def __init__(
        self,
        *,
        max_status_polls: int | None = None,
        status_poll_interval: float | None = None,
        video_max_status_polls: int = 36,
        video_status_poll_interval: float = 5.0,
        image_max_status_polls: int = 15,
        image_status_poll_interval: float = 2.0,
        publish_retry_attempts: int = 3,
        publish_retry_interval: float = 3.0,
    ) -> None:
        self._explicit_max_status_polls = max(1, int(max_status_polls)) if max_status_polls is not None else None
        self._explicit_status_poll_interval = (
            max(0.0, float(status_poll_interval)) if status_poll_interval is not None else None
        )
        self.video_max_status_polls = max(1, int(video_max_status_polls))
        self.video_status_poll_interval = max(0.0, float(video_status_poll_interval))
        self.image_max_status_polls = max(1, int(image_max_status_polls))
        self.image_status_poll_interval = max(0.0, float(image_status_poll_interval))
        self.max_status_polls = (
            self._explicit_max_status_polls
            if self._explicit_max_status_polls is not None
            else self.image_max_status_polls
        )
        self.status_poll_interval = (
            self._explicit_status_poll_interval
            if self._explicit_status_poll_interval is not None
            else self.image_status_poll_interval
        )
        self.publish_retry_attempts = max(1, int(publish_retry_attempts))
        self.publish_retry_interval = max(0.0, float(publish_retry_interval))

    def _resolve_ig_polling(self, media_type: str, payload: Mapping[str, Any]) -> tuple[int, float]:
        """Devuelve (max_polls, interval_s) adaptado a video/Reels vs imagen, respetando overrides explícitos."""
        is_video = media_type.upper() == "REELS" or bool(payload.get("video_url"))
        default_polls = self.video_max_status_polls if is_video else self.image_max_status_polls
        default_interval = self.video_status_poll_interval if is_video else self.image_status_poll_interval
        polls = self._explicit_max_status_polls if self._explicit_max_status_polls is not None else default_polls
        interval = (
            self._explicit_status_poll_interval
            if self._explicit_status_poll_interval is not None
            else default_interval
        )
        return polls, interval

    def _http_json(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: dict[str, Any] | None = None,
        timeout: int = 30,
        known_secrets: Iterable[str] = (),
    ) -> dict[str, Any]:
        secrets_list = tuple(known_secrets)
        safe_url = redact_text(url, secrets_list)
        data_bytes = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url=url, data=data_bytes, headers=headers, method=method)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                    if not raw.strip():
                        return {}
                    try:
                        parsed = json.loads(raw)
                    except json.JSONDecodeError as exc:
                        raise PublishError(f"Respuesta no-JSON desde {safe_url}") from exc
                    if not isinstance(parsed, dict):
                        raise PublishError(
                            f"Respuesta JSON inesperada (se esperaba objeto) desde {safe_url}"
                        )
                    return parsed
            except urllib.error.HTTPError as exc:
                if exc.code in {429, 500, 502, 503, 504} and attempt < 2:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else float(attempt + 1)
                    time.sleep(min(delay, 5.0))
                    continue
                err_detail = ""
                try:
                    raw_err = exc.read().decode("utf-8", errors="replace").strip()
                    if raw_err:
                        err_detail = f" — {redact_text(raw_err[:400], secrets_list)}"
                except Exception:
                    err_detail = ""
                raise PublishError(f"Error HTTP {exc.code} al llamar {safe_url}{err_detail}") from exc
            except urllib.error.URLError as exc:
                if attempt < 2:
                    time.sleep(float(attempt + 1))
                    continue
                reason_safe = redact_text(str(exc.reason), secrets_list)
                raise PublishError(f"Error de red al llamar {safe_url}: {reason_safe}") from exc
        raise PublishError(f"Agotados reintentos al llamar {safe_url}")

    def publish(self, deliverable: Deliverable, ctx: PublishContext) -> PublishResult:
        verify_live_guard(deliverable, ctx)
        ch = ctx.config.channels
        env = ctx.config.env
        known_secrets = collect_known_secrets(ctx.config)
        remote_id = ""
        executed_specs: list[dict[str, Any]] = []

        if deliverable.channel == "wp":
            wp_user = env[ch.wp_username_env]
            wp_pass = env[ch.wp_password_env]
            token_b64 = base64.b64encode(f"{wp_user}:{wp_pass}".encode("utf-8")).decode("ascii")
            wp_base = (env.get(ch.wp_base_url_env) or ch.wp_base_url).strip().rstrip("/")
            post_body = dict(deliverable.api_payload)
            if not ctx.allow_live_wp_publish:
                post_body["status"] = "draft"
            wp_post_url = f"{wp_base}{ch.wp_posts_endpoint}"
            wp_payload = {
                "title": post_body["title"],
                "slug": post_body["slug"],
                "status": post_body["status"],
                "excerpt": post_body["excerpt"],
                "content": post_body["content"],
                "categories": post_body["categories"],
                "tags": post_body["tags"],
            }
            if post_body["status"] == "future" and post_body.get("date_gmt"):
                wp_payload["date_gmt"] = post_body["date_gmt"]
            resp = self._http_json(
                "POST",
                wp_post_url,
                headers={"Authorization": f"Basic {token_b64}", "Content-Type": "application/json"},
                body=wp_payload,
                known_secrets=known_secrets,
            )
            remote_id = str(resp.get("id") or f"wp-{deliverable.slug}")
            executed_specs.append(
                {
                    "step": "wp_create_post",
                    "method": "POST",
                    "url": wp_post_url,
                    "headers": {
                        "Authorization": "Basic ***REDACTED***",
                        "Content-Type": "application/json",
                    },
                    "body": wp_payload,
                    "response": resp,
                }
            )

        elif deliverable.channel == "ig":
            meta_token = env[ch.meta_access_token_env]
            auth_headers = {"Authorization": f"Bearer {meta_token}", "Content-Type": "application/json"}
            get_headers = {"Authorization": f"Bearer {meta_token}"}
            ver = ch.meta_graph_api_version
            ig_uid = env[ch.ig_user_id_env].strip()
            base_graph = ch.meta_graph_base_url.rstrip("/")
            create_url = f"{base_graph}{ch.ig_create_container_endpoint.format(version=ver, ig_user_id=ig_uid)}"
            pub_url = f"{base_graph}{ch.ig_publish_container_endpoint.format(version=ver, ig_user_id=ig_uid)}"
            media_type = deliverable.api_payload["media_type"]

            if media_type == "CAROUSEL":
                real_child_ids: list[str] = []
                for idx, child in enumerate(deliverable.api_payload["children"], start=1):
                    child_resp = self._http_json(
                        "POST", create_url, headers=auth_headers, body=child, known_secrets=known_secrets
                    )
                    child_id = str(child_resp.get("id") or "").strip()
                    if not child_id:
                        raise PublishError(
                            redact_text(
                                f"Instagram no devolvió 'id' al crear ítem {idx} de CAROUSEL: {child_resp!r}",
                                known_secrets,
                            )
                        )
                    real_child_ids.append(child_id)
                    executed_specs.append(
                        {
                            "step": f"ig_carousel_child_{idx}",
                            "method": "POST",
                            "url": create_url,
                            "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                            "body": child,
                            "response": child_resp,
                        }
                    )

                parent_body = {
                    "media_type": "CAROUSEL",
                    "children": real_child_ids,
                    "caption": deliverable.api_payload["caption"],
                }
                parent_resp = self._http_json(
                    "POST", create_url, headers=auth_headers, body=parent_body, known_secrets=known_secrets
                )
                parent_id = str(parent_resp.get("id") or "").strip()
                if not parent_id:
                    raise PublishError(
                        redact_text(
                            f"Instagram no devolvió 'id' al crear contenedor padre CAROUSEL: {parent_resp!r}",
                            known_secrets,
                        )
                    )
                executed_specs.append(
                    {
                        "step": "ig_create_carousel_container",
                        "method": "POST",
                        "url": create_url,
                        "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                        "body": parent_body,
                        "response": parent_resp,
                    }
                )
            else:
                container_body = dict(deliverable.api_payload)
                parent_resp = self._http_json(
                    "POST", create_url, headers=auth_headers, body=container_body, known_secrets=known_secrets
                )
                parent_id = str(parent_resp.get("id") or "").strip()
                if not parent_id:
                    raise PublishError(
                        redact_text(
                            f"Instagram no devolvió 'id' al crear contenedor {media_type}: {parent_resp!r}",
                            known_secrets,
                        )
                    )
                executed_specs.append(
                    {
                        "step": "ig_create_media_container",
                        "method": "POST",
                        "url": create_url,
                        "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                        "body": container_body,
                        "response": parent_resp,
                    }
                )

            status_ep = ch.ig_check_status_endpoint.format(version=ver, container_id=parent_id)
            status_url = f"{base_graph}{status_ep}"
            max_polls, poll_interval = self._resolve_ig_polling(media_type, deliverable.api_payload)
            final_status = ""
            for poll_idx in range(max_polls):
                status_resp = self._http_json(
                    "GET", status_url, headers=get_headers, body=None, known_secrets=known_secrets
                )
                executed_specs.append(
                    {
                        "step": "ig_poll_container_status",
                        "method": "GET",
                        "url": status_url,
                        "headers": {"Authorization": "Bearer ***REDACTED***"},
                        "response": status_resp,
                    }
                )
                final_status = str(status_resp.get("status_code") or "").strip().upper()
                if final_status == "FINISHED":
                    break
                if final_status in {"ERROR", "EXPIRED"}:
                    detail_resp = status_resp
                    if final_status == "ERROR" and "status" not in status_resp:
                        try:
                            detail_url = f"{base_graph}/{ver}/{parent_id}?fields=status_code,status"
                            fetched = self._http_json(
                                "GET", detail_url, headers=get_headers, body=None, known_secrets=known_secrets
                            )
                            if isinstance(fetched, dict) and fetched.get("status"):
                                detail_resp = fetched
                        except Exception:
                            pass
                    raise PublishError(
                        redact_text(
                            f"Contenedor IG '{parent_id}' falló con status_code='{final_status}': {detail_resp!r}",
                            known_secrets,
                        )
                    )
                if final_status in {"IN_PROGRESS", ""}:
                    if poll_idx < max_polls - 1:
                        if poll_interval > 0:
                            time.sleep(poll_interval)
                        continue
                    raise PublishError(
                        f"Timeout esperando contenedor IG '{parent_id}' "
                        f"(último status_code='{final_status or 'vacío'}', intentos={max_polls})"
                    )
                raise PublishError(
                    f"Estado inesperado del contenedor IG '{parent_id}': '{final_status}'"
                )

            pub_body = {"creation_id": parent_id}
            pub_resp: dict[str, Any] = {}
            retry_sleep = 0.0 if poll_interval == 0.0 else self.publish_retry_interval
            for pub_attempt in range(self.publish_retry_attempts):
                try:
                    pub_resp = self._http_json(
                        "POST", pub_url, headers=auth_headers, body=pub_body, known_secrets=known_secrets
                    )
                    break
                except PublishError as pub_exc:
                    err_txt = str(pub_exc)
                    is_not_ready = (
                        "2207027" in err_txt
                        or '"code": 9007' in err_txt
                        or '"code":9007' in err_txt
                        or "not ready for publishing" in err_txt.lower()
                        or "media id is not available" in err_txt.lower()
                    )
                    if is_not_ready and pub_attempt < self.publish_retry_attempts - 1:
                        if retry_sleep > 0:
                            time.sleep(retry_sleep)
                        continue
                    raise
            executed_specs.append(
                {
                    "step": "ig_publish_media",
                    "method": "POST",
                    "url": pub_url,
                    "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                    "body": pub_body,
                    "response": pub_resp,
                }
            )
            remote_id = str(pub_resp.get("id") or parent_id)

        elif deliverable.channel == "fb":
            meta_token = env[ch.meta_access_token_env]
            explicit_page_token = env.get("META_PAGE_ACCESS_TOKEN", "").strip()
            active_fb_token = (
                explicit_page_token
                if explicit_page_token and not is_placeholder_value(explicit_page_token)
                else meta_token
            )
            if active_fb_token and active_fb_token not in known_secrets:
                known_secrets = [*known_secrets, active_fb_token]
            auth_headers = {"Authorization": f"Bearer {active_fb_token}", "Content-Type": "application/json"}
            ver = ch.meta_graph_api_version
            page_id = env[ch.fb_page_id_env].strip()
            base_graph = ch.meta_graph_base_url.rstrip("/")
            ep_key = deliverable.api_payload.get("endpoint", "feed")
            ep_map = {
                "feed": ch.fb_feed_endpoint,
                "photos": ch.fb_photos_endpoint,
                "videos": ch.fb_videos_endpoint,
            }
            fb_ep = ep_map[ep_key].format(version=ver, page_id=page_id)
            fb_url = f"{base_graph}{fb_ep}"
            fb_body = {k: v for k, v in deliverable.api_payload.items() if k != "endpoint"}
            try:
                fb_resp = self._http_json(
                    "POST", fb_url, headers=auth_headers, body=fb_body, known_secrets=known_secrets
                )
            except PublishError as first_exc:
                # Si se usó un System User Token directo y Meta exige Page Access Token, resolverlo vía GET /{page_id}?fields=access_token
                first_err = str(first_exc)
                if explicit_page_token or not any(code in first_err for code in ("HTTP 400", "HTTP 401", "HTTP 403")):
                    raise
                token_url = f"{base_graph}/{ver}/{page_id}?fields=access_token"
                page_info = self._http_json(
                    "GET",
                    token_url,
                    headers={"Authorization": f"Bearer {meta_token}"},
                    known_secrets=known_secrets,
                )
                resolved_page_token = str(page_info.get("access_token") or "").strip()
                if not resolved_page_token:
                    raise first_exc
                known_secrets = [*known_secrets, resolved_page_token]
                page_headers = {
                    "Authorization": f"Bearer {resolved_page_token}",
                    "Content-Type": "application/json",
                }
                fb_resp = self._http_json(
                    "POST", fb_url, headers=page_headers, body=fb_body, known_secrets=known_secrets
                )
            remote_id = str(fb_resp.get("id") or f"fb-{deliverable.slug}")
            executed_specs.append(
                {
                    "step": f"fb_publish_{ep_key}",
                    "method": "POST",
                    "url": fb_url,
                    "headers": {"Authorization": "Bearer ***REDACTED***", "Content-Type": "application/json"},
                    "body": fb_body,
                    "response": fb_resp,
                }
            )

        redacted_specs = redact_data(executed_specs, known_secrets)
        artifacts, audit_path = _write_artifacts_and_audit(
            deliverable,
            ctx,
            mode="live",
            remote_id=remote_id or f"live-{deliverable.channel}",
            requests_spec=redacted_specs,
        )
        return PublishResult(
            idempotency_key=deliverable.task.idempotency_key,
            mode="live",
            channel=deliverable.channel,
            slot=deliverable.slot,
            success=True,
            remote_id=remote_id,
            simulated_requests=redacted_specs,
            artifact_paths=artifacts,
            audit_log_path=audit_path,
        )


_SAFE_GIT_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")


def _resolve_pages_git_settings(config: AppConfig) -> tuple[str, str, str]:
    cf_cfg = config.channels.raw.get("cloudflare_pages")
    cf = cf_cfg if isinstance(cf_cfg, Mapping) else {}
    remote_env = str(cf.get("git_remote_env") or "CF_PAGES_GIT_REMOTE")
    branch_env = str(cf.get("git_branch_env") or "CF_PAGES_GIT_BRANCH")
    project_env = str(cf.get("project_name_env") or "CF_PAGES_PROJECT_NAME")

    remote = (config.env.get(remote_env) or "origin").strip()
    branch = (config.env.get(branch_env) or "main").strip()
    project = (config.env.get(project_env) or "clubspinning-online").strip()
    for label, val in (("git_remote", remote), ("git_branch", branch)):
        if not _SAFE_GIT_REF_RE.match(val) or ".." in val or is_placeholder_value(val):
            raise LiveGuardError(f"Configuración Git inválida para Cloudflare Pages ({label}): {val!r}")
    return remote, branch, project


def verify_pages_live_guard(ctx: PublishContext) -> tuple[str, str, str]:
    """Verifica guardas fail-closed antes de ejecutar git commit/push hacia GitHub -> Cloudflare Pages."""
    if not ctx.live:
        raise LiveGuardError("Intento de despliegue --live a Cloudflare Pages sin ctx.live=True")
    ch = ctx.config.channels
    allow_val = (ctx.config.env.get(ch.allow_live_env) or "").strip().lower()
    if allow_val != ch.live_required_value.strip().lower():
        raise LiveGuardError(
            f"Despliegue --live a Cloudflare Pages bloqueado: define {ch.allow_live_env}={ch.live_required_value}."
        )
    return _resolve_pages_git_settings(ctx.config)


def deploy_site_via_github(
    site_dir: Path,
    ctx: PublishContext,
    *,
    commit_message: str,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Despliega ``site_dir`` a GitHub para auto-deploy en Cloudflare Pages (protegido por ALLOW_LIVE_PUBLISH)."""
    remote, branch, project = verify_pages_live_guard(ctx)
    cwd = (repo_root or Path.cwd()).resolve()
    target = Path(site_dir).resolve()
    if not target.exists():
        raise PublishError(f"No existe el directorio estático '{target}' para desplegar en Cloudflare Pages")
    if not target.is_relative_to(cwd):
        raise PublishError(f"site_dir '{target}' debe estar dentro del repositorio Git '{cwd}'")

    rel_site = target.relative_to(cwd).as_posix()

    def _run_git(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return proc

    add_proc = _run_git(["git", "add", "--", rel_site])
    if add_proc.returncode != 0:
        raise PublishError(f"git add falló (código {add_proc.returncode}): {add_proc.stderr.strip()}")

    diff_proc = _run_git(["git", "diff", "--cached", "--quiet", "--", rel_site])
    if diff_proc.returncode == 0:
        return {
            "deployed": False,
            "reason": "no_changes",
            "remote": remote,
            "branch": branch,
            "project": project,
            "site_dir": rel_site,
        }

    commit_proc = _run_git(["git", "commit", "-m", commit_message, "--", rel_site])
    if commit_proc.returncode != 0:
        raise PublishError(f"git commit falló (código {commit_proc.returncode}): {commit_proc.stderr.strip()}")

    push_proc = _run_git(["git", "push", remote, branch])
    if push_proc.returncode != 0:
        raise PublishError(f"git push falló (código {push_proc.returncode}): {push_proc.stderr.strip()}")

    return {
        "deployed": True,
        "remote": remote,
        "branch": branch,
        "project": project,
        "site_dir": rel_site,
        "commit_message": commit_message,
    }


class CloudflarePagesPublisher:
    """Publicador estático HTML para Cloudflare Pages vía GitHub (dry-run por defecto)."""

    def __init__(self, site_dir: Path, *, repo_root: Path | None = None) -> None:
        self.site_dir = Path(site_dir)
        self.repo_root = repo_root

    def publish_article(
        self,
        deliverable: Deliverable,
        topic: Mapping[str, Any],
        ctx: PublishContext,
    ) -> tuple[PublishResult, SiteBuildResult]:
        if ctx.live:
            remote, branch, project = verify_pages_live_guard(ctx)
        else:
            remote, branch, project = _resolve_pages_git_settings(ctx.config)

        build_res = build_article_into_site(
            deliverable,
            topic,
            ctx.config,
            self.site_dir,
            ctx.run_date,
        )

        commit_msg = f"blog({ctx.run_date}): publicar {deliverable.slug} (Cloudflare Pages)"
        git_steps: list[dict[str, Any]] = [
            {
                "step": "cf_pages_build_static_html",
                "method": "LOCAL_BUILD",
                "url": f"{ctx.config.studio.sitio_web.rstrip('/')}/blog/{deliverable.slug}/",
                "output_files": [str(p) for p in build_res.article_paths]
                + [
                    str(build_res.blog_index_path),
                    str(build_res.sitemap_path),
                    str(build_res.robots_path),
                    str(build_res.headers_path),
                ],
                "total_posts": build_res.total_posts,
            },
            {
                "step": "cf_pages_git_push",
                "method": "GIT_PUSH",
                "url": f"git://{remote}/{branch}",
                "project": project,
                "commands": [
                    f"git add -- {self.site_dir.as_posix()}",
                    f'git commit -m "{commit_msg}" -- {self.site_dir.as_posix()}',
                    f"git push {remote} {branch}",
                ],
            },
        ]

        mode = "live" if ctx.live else "dry_run"
        remote_id = f"pages-{deliverable.slug}-{ctx.run_date}"
        if ctx.live:
            deploy_info = deploy_site_via_github(
                self.site_dir,
                ctx,
                commit_message=commit_msg,
                repo_root=self.repo_root,
            )
            git_steps[-1]["result"] = deploy_info
            remote_id = f"pages-live-{deliverable.slug}-{ctx.run_date}"

        known_secrets = collect_known_secrets(ctx.config)
        redacted_specs = redact_data(git_steps, known_secrets)
        artifacts, audit_path = _write_artifacts_and_audit(
            deliverable,
            ctx,
            mode=mode,
            remote_id=remote_id,
            requests_spec=redacted_specs,
        )
        all_artifacts = list(artifacts) + list(build_res.article_paths) + [
            build_res.blog_index_path,
            build_res.sitemap_path,
            build_res.robots_path,
        ]
        pub_res = PublishResult(
            idempotency_key=deliverable.task.idempotency_key,
            mode=mode,
            channel=deliverable.channel,
            slot=deliverable.slot,
            success=True,
            remote_id=remote_id,
            simulated_requests=redacted_specs,
            artifact_paths=all_artifacts,
            audit_log_path=audit_path,
        )
        return pub_res, build_res


def test_meta_connection(config: AppConfig, *, timeout: float = 20.0) -> dict[str, Any]:
    """Valida en modo solo lectura la conexión con Meta Graph API (Page, Page Token, IG y cuota)."""
    ch = config.channels
    env = config.env
    ver = ch.meta_graph_api_version
    base_graph = ch.meta_graph_base_url.rstrip("/")

    token = (env.get(ch.meta_access_token_env) or "").strip()
    page_id = (env.get(ch.fb_page_id_env) or "").strip()
    ig_id = (env.get(ch.ig_user_id_env) or "").strip()
    missing = [
        name
        for name, val in (
            (ch.meta_access_token_env, token),
            (ch.fb_page_id_env, page_id),
            (ch.ig_user_id_env, ig_id),
        )
        if not val or is_placeholder_value(val)
    ]
    if missing:
        raise LiveGuardError(f"Faltan variables Meta válidas en .env: {', '.join(missing)}")

    known_secrets = [token]
    pub = LivePublisher()
    headers = {"Authorization": f"Bearer {token}"}
    req_timeout = int(timeout)

    page_url = f"{base_graph}/{ver}/{page_id}?fields=id,name,access_token,instagram_business_account"
    page_resp = pub._http_json("GET", page_url, headers=headers, timeout=req_timeout, known_secrets=known_secrets)
    page_token_present = bool(str(page_resp.get("access_token") or "").strip())
    if page_token_present:
        known_secrets.append(str(page_resp["access_token"]))
    linked_ig = page_resp.get("instagram_business_account")
    linked_ig_id = str(linked_ig.get("id") or "") if isinstance(linked_ig, Mapping) else ""

    ig_url = f"{base_graph}/{ver}/{ig_id}?fields=id,username,media_count"
    ig_resp = pub._http_json("GET", ig_url, headers=headers, timeout=req_timeout, known_secrets=known_secrets)

    limit_url = f"{base_graph}/{ver}/{ig_id}/content_publishing_limit?fields=config,quota_usage"
    limit_resp = pub._http_json("GET", limit_url, headers=headers, timeout=req_timeout, known_secrets=known_secrets)

    return {
        "graph_api_version": ver,
        "page_id": str(page_resp.get("id") or page_id),
        "page_name": str(page_resp.get("name") or ""),
        "page_access_token_resolved": page_token_present,
        "page_linked_ig_id": linked_ig_id,
        "ig_user_id": str(ig_resp.get("id") or ig_id),
        "ig_username": str(ig_resp.get("username") or ""),
        "ig_media_count": ig_resp.get("media_count"),
        "ig_publishing_limit": redact_data(limit_resp, known_secrets),
    }


__all__ = [
    "CloudflarePagesPublisher",
    "DryRunPublisher",
    "LiveGuardError",
    "LivePublisher",
    "PublishContext",
    "PublishError",
    "PublishResult",
    "Publisher",
    "collect_known_secrets",
    "deploy_site_via_github",
    "redact_data",
    "redact_text",
    "test_meta_connection",
    "verify_live_guard",
    "verify_pages_live_guard",
]
