"""Motor de cadencia idempotente y persistencia atómica de estado (stdlib-only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any

from automation import AutomationError
from automation.config_loader import CadenceConfig, normalize_weekday


class StateError(AutomationError, RuntimeError):
    """Error al leer, validar o persistir el archivo de estado de cadencia."""


WEEKDAY_NAMES_EN: tuple[str, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

WEEKDAY_NAMES_ES: tuple[str, ...] = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)


@dataclass(frozen=True)
class ScheduledTask:
    idempotency_key: str
    run_date: str
    channel: str
    slot: str
    template_name: str
    topic_id: str | None
    linked_wp_topic_id: str | None
    requires_human_checkpoint: bool
    checkpoint_note: str
    status: str = "due"  # "due" | "skipped_idempotent"
    publish_hour_local: str = "12:00"


@dataclass
class CadenceState:
    schema_version: int = 1
    last_wp_post_date: str | None = None
    last_wp_topic_id: str | None = None
    last_wp_cluster: str | None = None
    last_kpi_date: str | None = None
    executed_keys: dict[str, dict[str, Any]] = field(default_factory=dict)
    used_topics_by_channel: dict[str, list[str]] = field(default_factory=dict)


def atomic_write_text(target: Path, content: str, encoding: str = "utf-8") -> None:
    """Escribe un archivo de forma atómica usando archivo temporal en el mismo directorio y os.replace."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        last_exc: PermissionError | None = None
        for attempt in range(3):
            try:
                os.replace(tmp_path, target)
                last_exc = None
                break
            except PermissionError as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(0.05)
        if last_exc is not None:
            raise last_exc
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def load_state(state_path: Path) -> CadenceState:
    """Carga el estado de cadencia desde JSON; falla con StateError si el archivo está corrupto."""
    path = Path(state_path)
    if not path.exists():
        return CadenceState()
    try:
        raw_text = path.read_text(encoding="utf-8-sig")
        data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StateError(f"No se pudo cargar estado válido desde '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise StateError(f"El estado en '{path}' debe ser un objeto JSON")

    executed_keys = data.get("executed_keys") or {}
    used_topics = data.get("used_topics_by_channel") or {}
    if not isinstance(executed_keys, dict) or not isinstance(used_topics, dict):
        raise StateError(f"Estructura inválida en '{path}': executed_keys/used_topics_by_channel")

    schema_raw = data.get("schema_version")
    if schema_raw is None:
        schema_version = 1
    elif isinstance(schema_raw, bool) or not isinstance(schema_raw, int):
        raise StateError(f"Campo 'schema_version' inválido en '{path}': se esperaba entero")
    else:
        schema_version = schema_raw

    for date_field in ("last_wp_post_date", "last_kpi_date"):
        date_val = data.get(date_field)
        if date_val is not None:
            if not isinstance(date_val, str):
                raise StateError(
                    f"Campo '{date_field}' inválido en '{path}': se esperaba cadena ISO YYYY-MM-DD"
                )
            try:
                date.fromisoformat(date_val)
            except ValueError as exc:
                raise StateError(
                    f"Campo '{date_field}' inválido en '{path}': fecha ISO inválida '{date_val}'"
                ) from exc

    return CadenceState(
        schema_version=schema_version,
        last_wp_post_date=data.get("last_wp_post_date"),
        last_wp_topic_id=data.get("last_wp_topic_id"),
        last_wp_cluster=data.get("last_wp_cluster"),
        last_kpi_date=data.get("last_kpi_date"),
        executed_keys={str(k): dict(v) for k, v in executed_keys.items() if isinstance(v, dict)},
        used_topics_by_channel={str(k): [str(x) for x in v] for k, v in used_topics.items() if isinstance(v, list)},
    )


def save_state(state_path: Path, state: CadenceState) -> None:
    """Persiste CadenceState atómicamente en formato JSON UTF-8 legible."""
    payload = {
        "schema_version": state.schema_version,
        "last_wp_post_date": state.last_wp_post_date,
        "last_wp_topic_id": state.last_wp_topic_id,
        "last_wp_cluster": state.last_wp_cluster,
        "last_kpi_date": state.last_kpi_date,
        "executed_keys": state.executed_keys,
        "used_topics_by_channel": state.used_topics_by_channel,
    }
    serialized = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    atomic_write_text(state_path, serialized, encoding="utf-8")


def is_wp_due(target_date: date, last_wp_post_date: str | None, cadence: CadenceConfig) -> bool:
    """Evalúa la regla determinista de cadencia cada 2–3 días para WordPress."""
    if not cadence.wp_enabled:
        return False
    if last_wp_post_date is None:
        return True
    last_dt = date.fromisoformat(last_wp_post_date)
    days_since = (target_date - last_dt).days
    if days_since < cadence.wp_min_interval_days:
        return False
    if days_since >= cadence.wp_max_interval_days:
        return True
    if not cadence.wp_target_days_of_week:
        return True
    return target_date.weekday() in cadence.wp_target_days_of_week


def select_topic(
    backlog: list[dict[str, Any]],
    used_ids: list[str],
    prefer_different_cluster: str | None = None,
) -> dict[str, Any]:
    """Selecciona el siguiente tema sin repetir consecutivos y rotando clústeres."""
    if not backlog:
        raise StateError("El banco de temas (topic_backlog) está vacío")

    used_set = set(used_ids)
    last_id = used_ids[-1] if used_ids else None
    candidates = [t for t in backlog if str(t["id"]) not in used_set]
    if not candidates:
        # Al completar toda la vuelta al backlog, reiniciar evitando repetir el inmediatamente anterior
        candidates = [t for t in backlog if str(t["id"]) != last_id] or list(backlog)

    if prefer_different_cluster:
        diff_cluster = [t for t in candidates if t.get("cluster") != prefer_different_cluster]
        if diff_cluster:
            return diff_cluster[0]
    return candidates[0]


def _slot_applies_today(slot_cfg: dict[str, Any], target_date: date) -> bool:
    days_raw = slot_cfg.get("days_of_week")
    if not days_raw:
        return True
    allowed_weekdays = {normalize_weekday(d) for d in days_raw}
    return target_date.weekday() in allowed_weekdays


def _resolve_slot_template(slot_cfg: dict[str, Any], target_date: date) -> str:
    by_weekday = slot_cfg.get("schedule_by_weekday")
    if isinstance(by_weekday, dict) and by_weekday:
        weekday_en = WEEKDAY_NAMES_EN[target_date.weekday()]
        if weekday_en in by_weekday:
            return str(by_weekday[weekday_en])
    template = slot_cfg.get("template")
    if isinstance(template, str) and template.strip():
        return template.strip()
    raise StateError(f"No se pudo determinar plantilla para slot de cadencia: {slot_cfg!r}")


def _checkpoint_note_for(cadence: CadenceConfig, stage: str) -> tuple[bool, str]:
    notes = [
        str(cp.get("action", "")).strip()
        for cp in cadence.human_checkpoints
        if str(cp.get("stage", "")).lower() == stage.lower() and str(cp.get("action", "")).strip()
    ]
    if notes:
        return True, " | ".join(notes)
    return False, ""


def compute_due_tasks(
    target_date: date,
    state: CadenceState,
    cadence: CadenceConfig,
    backlog: list[dict[str, Any]],
    channel_filter: str = "all",
    include_kpi: bool = False,
) -> list[ScheduledTask]:
    """Calcula tareas programadas para target_date respetando idempotencia y rotación sin duplicados."""
    if not backlog:
        raise StateError("No hay temas en topic_backlog.json")

    channel_filter_norm = channel_filter.strip().lower()
    if channel_filter_norm not in {"all", "wp", "ig", "fb"}:
        raise StateError(f"Filtro de canal inválido: '{channel_filter}'")

    date_iso = target_date.isoformat()
    tasks: list[ScheduledTask] = []
    backlog_by_id = {str(t["id"]): t for t in backlog}

    # 1. WordPress (cada 2–3 días)
    today_wp_topic_id: str | None = state.last_wp_topic_id
    wp_slot = cadence.wp_slot
    wp_key = f"{date_iso}:wp:{wp_slot}"
    if channel_filter_norm in {"all", "wp"} and cadence.wp_enabled:
        if wp_key in state.executed_keys:
            recorded_tid = state.executed_keys[wp_key].get("topic_id") or state.last_wp_topic_id
            today_wp_topic_id = recorded_tid
            recorded_topic = backlog_by_id.get(str(recorded_tid), backlog[0])
            wp_tpl = f"wordpress/{recorded_topic.get('wp_template_type', 'articulo_educativo')}.md"
            cp_req, cp_note = _checkpoint_note_for(cadence, "wordpress")
            tasks.append(
                ScheduledTask(
                    idempotency_key=wp_key,
                    run_date=date_iso,
                    channel="wp",
                    slot=wp_slot,
                    template_name=wp_tpl,
                    topic_id=str(recorded_topic["id"]),
                    linked_wp_topic_id=str(recorded_topic["id"]),
                    requires_human_checkpoint=cp_req,
                    checkpoint_note=cp_note,
                    status="skipped_idempotent",
                    publish_hour_local=cadence.wp_publish_hour_local,
                )
            )
        elif is_wp_due(target_date, state.last_wp_post_date, cadence):
            used_wp = state.used_topics_by_channel.get(f"wp:{wp_slot}", [])
            selected_wp = select_topic(backlog, used_wp, prefer_different_cluster=state.last_wp_cluster)
            today_wp_topic_id = str(selected_wp["id"])
            wp_tpl = f"wordpress/{selected_wp.get('wp_template_type', 'articulo_educativo')}.md"
            cp_req, cp_note = _checkpoint_note_for(cadence, "wordpress")
            tasks.append(
                ScheduledTask(
                    idempotency_key=wp_key,
                    run_date=date_iso,
                    channel="wp",
                    slot=wp_slot,
                    template_name=wp_tpl,
                    topic_id=today_wp_topic_id,
                    linked_wp_topic_id=today_wp_topic_id,
                    requires_human_checkpoint=cp_req,
                    checkpoint_note=cp_note,
                    status="due",
                    publish_hour_local=cadence.wp_publish_hour_local,
                )
            )

    # 2. Instagram (slots diarios)
    if channel_filter_norm in {"all", "ig"} and cadence.ig_enabled:
        for slot_name, slot_cfg in cadence.ig_daily_slots.items():
            if not _slot_applies_today(slot_cfg, target_date):
                continue
            ig_key = f"{date_iso}:ig:{slot_name}"
            tpl_name = _resolve_slot_template(slot_cfg, target_date)
            pub_hour = str(slot_cfg.get("publish_hour_local") or "12:30")
            cp_req, cp_note = _checkpoint_note_for(cadence, "instagram")
            if ig_key in state.executed_keys:
                rec_tid = state.executed_keys[ig_key].get("topic_id")
                tasks.append(
                    ScheduledTask(
                        idempotency_key=ig_key,
                        run_date=date_iso,
                        channel="ig",
                        slot=slot_name,
                        template_name=tpl_name,
                        topic_id=str(rec_tid) if rec_tid else None,
                        linked_wp_topic_id=today_wp_topic_id,
                        requires_human_checkpoint=cp_req,
                        checkpoint_note=cp_note,
                        status="skipped_idempotent",
                        publish_hour_local=pub_hour,
                    )
                )
            else:
                used_ig = state.used_topics_by_channel.get(f"ig:{slot_name}", [])
                selected_ig = select_topic(backlog, used_ig)
                tasks.append(
                    ScheduledTask(
                        idempotency_key=ig_key,
                        run_date=date_iso,
                        channel="ig",
                        slot=slot_name,
                        template_name=tpl_name,
                        topic_id=str(selected_ig["id"]),
                        linked_wp_topic_id=today_wp_topic_id,
                        requires_human_checkpoint=cp_req,
                        checkpoint_note=cp_note,
                        status="due",
                        publish_hour_local=pub_hour,
                    )
                )

    # 3. Facebook (slots diarios)
    if channel_filter_norm in {"all", "fb"} and cadence.fb_enabled:
        for slot_name, slot_cfg in cadence.fb_daily_slots.items():
            if not _slot_applies_today(slot_cfg, target_date):
                continue
            fb_key = f"{date_iso}:fb:{slot_name}"
            tpl_name = _resolve_slot_template(slot_cfg, target_date)
            pub_hour = str(slot_cfg.get("publish_hour_local") or "13:00")
            cp_req, cp_note = _checkpoint_note_for(cadence, "instagram_facebook")
            if fb_key in state.executed_keys:
                rec_tid = state.executed_keys[fb_key].get("topic_id")
                tasks.append(
                    ScheduledTask(
                        idempotency_key=fb_key,
                        run_date=date_iso,
                        channel="fb",
                        slot=slot_name,
                        template_name=tpl_name,
                        topic_id=str(rec_tid) if rec_tid else None,
                        linked_wp_topic_id=today_wp_topic_id,
                        requires_human_checkpoint=cp_req,
                        checkpoint_note=cp_note,
                        status="skipped_idempotent",
                        publish_hour_local=pub_hour,
                    )
                )
            else:
                used_fb = state.used_topics_by_channel.get(f"fb:{slot_name}", [])
                is_blog_share = tpl_name.endswith("post_articulo_blog.md")
                if is_blog_share and today_wp_topic_id and today_wp_topic_id in backlog_by_id:
                    # Enlace directo al artículo WordPress activo si aún no se compartió en el ciclo actual
                    last_fb_id = used_fb[-1] if used_fb else None
                    if today_wp_topic_id != last_fb_id and (
                        today_wp_topic_id not in used_fb or len(set(used_fb)) >= len(backlog)
                    ):
                        selected_fb = backlog_by_id[today_wp_topic_id]
                    else:
                        selected_fb = select_topic(backlog, used_fb)
                else:
                    selected_fb = select_topic(backlog, used_fb)
                tasks.append(
                    ScheduledTask(
                        idempotency_key=fb_key,
                        run_date=date_iso,
                        channel="fb",
                        slot=slot_name,
                        template_name=tpl_name,
                        topic_id=str(selected_fb["id"]),
                        linked_wp_topic_id=today_wp_topic_id,
                        requires_human_checkpoint=cp_req,
                        checkpoint_note=cp_note,
                        status="due",
                        publish_hour_local=pub_hour,
                    )
                )

    # 4. Reporte semanal KPI (opcional en run-cycle, activo en simulate)
    if include_kpi and channel_filter_norm == "all" and cadence.weekly_kpi_enabled:
        kpi_due = target_date.weekday() == cadence.weekly_kpi_day
        if not kpi_due and state.last_kpi_date is not None:
            kpi_due = (target_date - date.fromisoformat(state.last_kpi_date)).days >= 7
        if kpi_due:
            kpi_slot = cadence.weekly_kpi_slot
            kpi_key = f"{date_iso}:kpi:{kpi_slot}"
            cp_req, cp_note = _checkpoint_note_for(cadence, "weekly_kpi")
            status = "skipped_idempotent" if kpi_key in state.executed_keys else "due"
            tasks.append(
                ScheduledTask(
                    idempotency_key=kpi_key,
                    run_date=date_iso,
                    channel="kpi",
                    slot=kpi_slot,
                    template_name=cadence.weekly_kpi_template,
                    topic_id=None,
                    linked_wp_topic_id=today_wp_topic_id,
                    requires_human_checkpoint=cp_req,
                    checkpoint_note=cp_note,
                    status=status,
                    publish_hour_local=cadence.weekly_kpi_hour_local,
                )
            )

    return tasks


def mark_task_executed(
    state: CadenceState,
    task: ScheduledTask,
    *,
    mode: str,
    topic_cluster: str | None = None,
    content_hash: str = "",
    artifact_paths: list[str] | None = None,
    remote_id: str | None = None,
    backlog_size: int | None = None,
) -> None:
    """Registra la ejecución exitosa de una tarea en CadenceState sin duplicar claves."""
    state.executed_keys[task.idempotency_key] = {
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "channel": task.channel,
        "slot": task.slot,
        "topic_id": task.topic_id,
        "linked_wp_topic_id": task.linked_wp_topic_id,
        "content_hash": content_hash,
        "artifact_paths": list(artifact_paths or []),
        "remote_id": remote_id,
    }
    if task.topic_id:
        pool_key = f"{task.channel}:{task.slot}"
        used = state.used_topics_by_channel.setdefault(pool_key, [])
        # Solo reiniciar el ciclo cuando ya se cubrió todo el backlog (evita reinicios prematuros)
        if task.topic_id in used and (backlog_size is None or len(set(used)) >= backlog_size):
            last = used[-1]
            used.clear()
            if last != task.topic_id:
                used.append(last)
        used.append(task.topic_id)

    if task.channel == "wp":
        state.last_wp_post_date = task.run_date
        state.last_wp_topic_id = task.topic_id
        if topic_cluster:
            state.last_wp_cluster = topic_cluster
    elif task.channel == "kpi":
        state.last_kpi_date = task.run_date


__all__ = [
    "CadenceState",
    "ScheduledTask",
    "StateError",
    "WEEKDAY_NAMES_EN",
    "WEEKDAY_NAMES_ES",
    "atomic_write_text",
    "compute_due_tasks",
    "is_wp_due",
    "load_state",
    "mark_task_executed",
    "save_state",
    "select_topic",
]
