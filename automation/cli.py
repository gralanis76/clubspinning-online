"""Interfaz de línea de comandos para Club Spinning Automation (Windows/OneDrive/UTF-8 safe)."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import sys
import time
from typing import Sequence
import urllib.error
import urllib.request

from automation import AutomationError
from automation.cadence_engine import (
    ScheduledTask,
    atomic_write_text,
    compute_due_tasks,
    load_state,
    mark_task_executed,
    save_state,
)
from automation.config_loader import load_config
from automation.content_generator import Deliverable, generate_deliverable, load_backlog
from automation.kpi_reporter import generate_weekly_report
from automation.publishers import (
    CloudflarePagesPublisher,
    DryRunPublisher,
    LivePublisher,
    PublishContext,
    collect_known_secrets,
    deploy_site_via_github,
    redact_text,
    test_meta_connection,
    verify_live_guard,
    verify_pages_live_guard,
)
from automation.reel_builder import build_reel_mp4
from automation.site_builder import build_site_from_topics
from automation.validators import validate_workspace


def _reconfigure_stdio_utf8() -> None:
    """Evita UnicodeEncodeError en consolas Windows cp1252 cuando PYTHONUTF8 no está definido."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _parse_date(value: str | None) -> date:
    if not value:
        return date.today()
    return date.fromisoformat(value)


def _cmd_validate(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).expanduser().resolve()
    config_dir = Path(args.config_dir).expanduser()
    if not config_dir.is_absolute():
        config_dir = workspace / config_dir

    report = validate_workspace(
        workspace,
        config_dir=config_dir,
        strict_secrets=bool(args.strict_secrets),
    )
    for chk in report.checks:
        status_label = "OK" if chk.passed else "FAIL"
        print(f"[{status_label}] {chk.name}: {chk.details}")

    if not report.passed:
        print("Validación fallida:", file=sys.stderr)
        for err in report.errors:
            print(f" - {err}", file=sys.stderr)
        return 1

    print("Validación completada exitosamente (0 errores).")
    return 0


def _check_public_media_url(url: str, *, timeout: int = 10) -> tuple[bool, str]:
    """Verifica con HEAD que la URL pública devuelva 200 OK con Content-Type multimedia real (no HTML)."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "ClubSpinningBot/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if not (200 <= status < 300):
                return False, f"HTTP {status}"
            headers = getattr(resp, "headers", None)
            content_type = str(headers.get("Content-Type") or "").lower() if headers is not None else ""
            content_len_raw = str(headers.get("Content-Length") or "").strip() if headers is not None else ""
            if content_type.startswith("text/html"):
                return False, f"Content-Type inesperado '{content_type}'"
            lower_url = url.lower().split("?", 1)[0]
            if lower_url.endswith((".mp4", ".mov")) and content_type:
                if not (content_type.startswith("video/") or content_type.startswith("application/octet-stream")):
                    return False, f"Content-Type no es video ('{content_type}')"
            if content_len_raw.isdigit() and int(content_len_raw) <= 0:
                return False, "Content-Length=0"
            return True, "OK"
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        return False, str(exc)


def _wait_for_public_media_url(url: str, *, max_wait_seconds: int = 90, poll_interval: float = 5.0) -> None:
    """Espera a que Cloudflare sirva 200 OK multimedia real para el archivo MP4/JPG antes de llamar a Instagram Graph API."""
    deadline = time.monotonic() + max_wait_seconds
    last_err = "timeout"
    while time.monotonic() <= deadline:
        ok, detail = _check_public_media_url(url)
        if ok:
            return
        last_err = detail
        time.sleep(poll_interval)
    raise AutomationError(f"El video Reel '{url}' no estuvo disponible en Cloudflare tras {max_wait_seconds}s ({last_err})")


def _execute_single_day(
    *,
    run_date: date,
    channel: str,
    live: bool,
    out_dir: Path,
    state_file: Path,
    config_dir: Path,
    data_dir: Path,
    templates_dir: Path,
    metrics_path: Path,
    include_kpi: bool = False,
    web_target: str = "wp",
    site_dir: Path | None = None,
) -> dict[str, object]:
    config = load_config(config_dir)
    backlog = load_backlog(data_dir)
    backlog_by_id = {str(t["id"]): t for t in backlog}
    state = load_state(state_file)

    tasks = compute_due_tasks(
        run_date,
        state,
        config.cadence,
        backlog,
        channel_filter=channel,
        include_kpi=include_kpi,
    )

    publisher = LivePublisher() if live else DryRunPublisher()
    effective_site_dir = site_dir if site_dir is not None else (out_dir / "site")
    pages_publisher = CloudflarePagesPublisher(effective_site_dir) if web_target == "pages" else None
    ctx = PublishContext(
        config=config,
        out_dir=out_dir,
        run_date=run_date.isoformat(),
        live=live,
    )

    prepared_deliverables: dict[str, tuple[dict[str, object], Deliverable]] = {}
    for task in tasks:
        if task.status == "skipped_idempotent" or task.channel == "kpi":
            continue
        if not task.topic_id or task.topic_id not in backlog_by_id:
            raise AutomationError(f"Tema inválido en tarea '{task.idempotency_key}': {task.topic_id!r}")
        topic = backlog_by_id[task.topic_id]
        deliverable = generate_deliverable(task, topic, config, templates_dir)
        prepared_deliverables[task.idempotency_key] = (topic, deliverable)

    if live:
        for task in tasks:
            if task.idempotency_key in prepared_deliverables:
                _, deliverable = prepared_deliverables[task.idempotency_key]
                if web_target == "pages" and deliverable.channel == "wp":
                    verify_pages_live_guard(ctx)
                else:
                    verify_live_guard(deliverable, ctx)

    executed_count = 0
    skipped_count = 0
    failed_count = 0
    failed_errors: list[str] = []
    results_summary: list[dict[str, object]] = []
    known_secrets = collect_known_secrets(config)

    for task in tasks:
        if task.status == "skipped_idempotent":
            skipped_count += 1
            results_summary.append(
                {
                    "idempotency_key": task.idempotency_key,
                    "channel": task.channel,
                    "slot": task.slot,
                    "status": "skipped_idempotent",
                    "topic_id": task.topic_id,
                }
            )
            continue

        try:
            if task.channel == "kpi":
                kpi_summary, md_path, json_path = generate_weekly_report(
                    metrics_path,
                    config,
                    run_date,
                    out_dir / run_date.isoformat(),
                )
                mark_task_executed(
                    state,
                    task,
                    mode="dry_run" if not live else "live",
                    artifact_paths=[str(md_path), str(json_path)],
                    remote_id=f"kpi-{run_date.isoformat()}",
                )
                if live:
                    save_state(state_file, state)
                executed_count += 1
                results_summary.append(
                    {
                        "idempotency_key": task.idempotency_key,
                        "channel": "kpi",
                        "slot": task.slot,
                        "status": "executed",
                        "show_up_pct": kpi_summary.show_up_pct,
                        "artifacts": [str(md_path), str(json_path)],
                    }
                )
                continue

            topic, deliverable = prepared_deliverables[task.idempotency_key]
            auto_gen_reels = (config.env.get("AUTO_GENERATE_REELS") or "").strip().lower() == "true"
            skip_placeholder_reels = (config.env.get("SKIP_UNPUBLISHED_REELS") or "").strip().lower() == "true"
            is_ig_reel = deliverable.channel == "ig" and deliverable.api_payload.get("media_type") == "REELS"

            if live and is_ig_reel and auto_gen_reels:
                reel_site = site_dir if site_dir is not None else Path("site")
                expected_reel_path = reel_site / "media-preview" / f"{deliverable.slug}-reel.mp4"
                expected_public_url = f"{config.studio.sitio_web.rstrip('/')}/media-preview/{deliverable.slug}-reel.mp4"
                if (
                    expected_reel_path.exists()
                    and expected_reel_path.stat().st_size > 10_000
                    and _check_public_media_url(expected_public_url)[0]
                ):
                    deliverable.api_payload["video_url"] = expected_public_url
                else:
                    reel_res = build_reel_mp4(topic, config, reel_site)
                    deliverable.api_payload["video_url"] = reel_res.public_url
                    deploy_site_via_github(
                        reel_site,
                        ctx,
                        commit_message=f"media({run_date.isoformat()}): publicar reel {deliverable.slug}.mp4 en Cloudflare",
                    )
                    _wait_for_public_media_url(reel_res.public_url, max_wait_seconds=120, poll_interval=5.0)

            is_placeholder_reel = (
                live
                and not auto_gen_reels
                and skip_placeholder_reels
                and is_ig_reel
                and "/media-preview/" in str(deliverable.api_payload.get("video_url") or "")
            )
            if pages_publisher is not None and deliverable.channel == "wp":
                pub_res, _ = pages_publisher.publish_article(deliverable, topic, ctx)
            elif is_placeholder_reel:
                dry_ctx = PublishContext(
                    config=config,
                    out_dir=out_dir,
                    run_date=run_date.isoformat(),
                    live=False,
                )
                pub_res = DryRunPublisher().publish(deliverable, dry_ctx)
            else:
                pub_res = publisher.publish(deliverable, ctx)
            mark_task_executed(
                state,
                task,
                mode=pub_res.mode,
                topic_cluster=str(topic.get("cluster") or ""),
                content_hash=deliverable.content_hash,
                artifact_paths=[str(p) for p in pub_res.artifact_paths],
                remote_id=pub_res.remote_id,
                backlog_size=len(backlog),
            )
            if live:
                save_state(state_file, state)
            executed_count += 1
            results_summary.append(
                {
                    "idempotency_key": task.idempotency_key,
                    "channel": task.channel,
                    "slot": task.slot,
                    "status": "executed",
                    "topic_id": task.topic_id,
                    "slug": deliverable.slug,
                    "remote_id": pub_res.remote_id,
                    "requires_human_checkpoint": task.requires_human_checkpoint,
                }
            )
        except (AutomationError, ValueError, OSError) as exc:
            if not live:
                raise
            safe_err = redact_text(str(exc), known_secrets)
            failed_count += 1
            failed_errors.append(f"{task.idempotency_key}: {safe_err}")
            print(f"[ERROR] {task.idempotency_key}: {safe_err}", file=sys.stderr)
            results_summary.append(
                {
                    "idempotency_key": task.idempotency_key,
                    "channel": task.channel,
                    "slot": task.slot,
                    "status": "failed",
                    "topic_id": task.topic_id,
                    "error": safe_err,
                }
            )

    save_state(state_file, state)
    return {
        "date": run_date.isoformat(),
        "mode": "live" if live else "dry_run",
        "web_target": web_target,
        "executed": executed_count,
        "skipped_idempotent": skipped_count,
        "failed": failed_count,
        "errors": failed_errors,
        "tasks": results_summary,
    }


def _cmd_run_cycle(args: argparse.Namespace) -> int:
    run_dt = _parse_date(args.date)
    out_dir = Path(args.out_dir).expanduser()
    state_file = Path(args.state_file).expanduser()
    config_dir = Path(args.config_dir).expanduser()
    data_dir = Path(args.data_dir).expanduser()
    templates_dir = Path(args.templates_dir).expanduser()
    metrics_path = data_dir / "sample_metrics.json"
    site_dir = Path(args.site_dir).expanduser() if args.site_dir else None

    summary = _execute_single_day(
        run_date=run_dt,
        channel=args.channel,
        live=bool(args.live),
        out_dir=out_dir,
        state_file=state_file,
        config_dir=config_dir,
        data_dir=data_dir,
        templates_dir=templates_dir,
        metrics_path=metrics_path,
        include_kpi=bool(args.include_kpi),
        web_target=args.web_target,
        site_dir=site_dir,
    )
    failed = int(summary.get("failed") or 0)
    failed_suffix = f", {failed} fallidas" if failed else ""
    print(
        f"Ciclo {summary['date']} ({summary['mode']}, web={summary['web_target']}): "
        f"{summary['executed']} ejecutadas, {summary['skipped_idempotent']} omitidas por idempotencia{failed_suffix}."
    )
    return 1 if failed > 0 else 0


def _cmd_simulate(args: argparse.Namespace) -> int:
    if args.days < 1:
        print("Error: --days debe ser >= 1", file=sys.stderr)
        return 1

    start_dt = _parse_date(args.start_date)
    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    sim_state_file = out_dir / "simulation_state.json"
    if sim_state_file.exists():
        sim_state_file.unlink()

    config_dir = Path(args.config_dir).expanduser()
    data_dir = Path(args.data_dir).expanduser()
    templates_dir = Path(args.templates_dir).expanduser()
    metrics_path = data_dir / "sample_metrics.json"
    site_dir = Path(args.site_dir).expanduser() if args.site_dir else (out_dir / "site")

    days_log: list[dict[str, object]] = []
    wp_dates: list[str] = []
    kpi_dates: list[str] = []
    ig_count = 0
    fb_count = 0

    for offset in range(args.days):
        cur_dt = start_dt + timedelta(days=offset)
        day_res = _execute_single_day(
            run_date=cur_dt,
            channel="all",
            live=False,
            out_dir=out_dir,
            state_file=sim_state_file,
            config_dir=config_dir,
            data_dir=data_dir,
            templates_dir=templates_dir,
            metrics_path=metrics_path,
            include_kpi=True,
            web_target=args.web_target,
            site_dir=site_dir,
        )
        days_log.append(day_res)
        for t in day_res["tasks"]:  # type: ignore[index]
            ch = t["channel"]
            if ch == "wp":
                wp_dates.append(cur_dt.isoformat())
            elif ch == "ig":
                ig_count += 1
            elif ch == "fb":
                fb_count += 1
            elif ch == "kpi":
                kpi_dates.append(cur_dt.isoformat())

    sim_summary = {
        "start_date": start_dt.isoformat(),
        "days": args.days,
        "web_target": args.web_target,
        "wp_articles_count": len(wp_dates),
        "wp_dates": wp_dates,
        "ig_tasks_count": ig_count,
        "fb_tasks_count": fb_count,
        "kpi_reports_count": len(kpi_dates),
        "kpi_dates": kpi_dates,
        "daily_runs": days_log,
    }
    summary_json = out_dir / "simulation_summary.json"
    summary_md = out_dir / "simulation_summary.md"
    atomic_write_text(
        summary_json,
        json.dumps(sim_summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    web_label = "Cloudflare Pages HTML" if args.web_target == "pages" else "WordPress"
    md_lines = [
        f"# Simulación Orgánica de {args.days} Días ({start_dt.isoformat()})",
        "",
        f"- **Artículos {web_label} (cada 2–3 días):** {len(wp_dates)} ({', '.join(wp_dates) or 'ninguno'})",
        f"- **Entregables Instagram (diarios):** {ig_count}",
        f"- **Entregables Facebook (diarios):** {fb_count}",
        f"- **Reportes KPI semanales:** {len(kpi_dates)} ({', '.join(kpi_dates) or 'ninguno'})",
        "",
        "## Detalle por día",
        "",
    ]
    for d in days_log:
        task_labels = [f"{t['channel']}:{t['slot']}({t.get('topic_id') or 'kpi'})" for t in d["tasks"]]  # type: ignore[index]
        md_lines.append(f"- **{d['date']}**: {', '.join(task_labels)}")
    atomic_write_text(summary_md, "\n".join(md_lines) + "\n", encoding="utf-8")

    print(
        f"Simulación de {args.days} días completada en '{out_dir}' (web={args.web_target}): "
        f"{len(wp_dates)} artículos, {ig_count} IG, {fb_count} FB, {len(kpi_dates)} KPI."
    )
    return 0


def _cmd_build_site(args: argparse.Namespace) -> int:
    run_dt = _parse_date(args.date)
    config = load_config(Path(args.config_dir).expanduser())
    backlog = load_backlog(Path(args.data_dir).expanduser())
    templates_dir = Path(args.templates_dir).expanduser()
    site_dir = Path(args.site_dir).expanduser()

    selected = backlog
    if args.topic_id:
        selected = [t for t in backlog if str(t["id"]) == args.topic_id]
        if not selected:
            raise AutomationError(f"No se encontró el tema '{args.topic_id}' en topic_backlog.json")
    elif args.topics is not None:
        if args.topics < 1:
            raise AutomationError("--topics debe ser >= 1")
        selected = backlog[: args.topics]

    deliverables: list[Deliverable] = []
    for idx, topic in enumerate(selected):
        tpl_type = str(topic.get("wp_template_type") or "articulo_educativo")
        task = ScheduledTask(
            idempotency_key=f"{run_dt.isoformat()}:wp:build_{idx + 1}",
            run_date=run_dt.isoformat(),
            channel="wp",
            slot=config.cadence.wp_slot,
            template_name=f"wordpress/{tpl_type}.md",
            topic_id=str(topic["id"]),
            linked_wp_topic_id=str(topic["id"]),
            requires_human_checkpoint=False,
            checkpoint_note="Revisión editorial antes de git push a Cloudflare Pages.",
            publish_hour_local=config.cadence.wp_publish_hour_local,
        )
        deliverables.append(generate_deliverable(task, topic, config, templates_dir))

    res = build_site_from_topics(selected, deliverables, config, site_dir, run_dt)
    print(
        f"Sitio estático generado en '{res.site_dir}': {len(selected)} artículos procesados "
        f"({res.total_posts} totales en manifiesto) | Index: {res.blog_index_path} | Sitemap: {res.sitemap_path}"
    )
    return 0


def _cmd_publish_pages(args: argparse.Namespace) -> int:
    run_dt = _parse_date(args.date)
    out_dir = Path(args.out_dir).expanduser()
    state_file = Path(args.state_file).expanduser()
    config_dir = Path(args.config_dir).expanduser()
    data_dir = Path(args.data_dir).expanduser()
    templates_dir = Path(args.templates_dir).expanduser()
    site_dir = Path(args.site_dir).expanduser()

    summary = _execute_single_day(
        run_date=run_dt,
        channel="wp",
        live=bool(args.live),
        out_dir=out_dir,
        state_file=state_file,
        config_dir=config_dir,
        data_dir=data_dir,
        templates_dir=templates_dir,
        metrics_path=data_dir / "sample_metrics.json",
        include_kpi=False,
        web_target="pages",
        site_dir=site_dir,
    )
    print(
        f"Publicación Cloudflare Pages {summary['date']} ({summary['mode']}): "
        f"{summary['executed']} ejecutadas, {summary['skipped_idempotent']} omitidas por idempotencia | "
        f"Salida estática: {site_dir}"
    )
    return 0


def _cmd_build_reel(args: argparse.Namespace) -> int:
    config = load_config(Path(args.config_dir).expanduser())
    backlog = load_backlog(Path(args.data_dir).expanduser())
    site_dir = Path(args.site_dir).expanduser()
    matches = [t for t in backlog if str(t["id"]) == args.topic_id or str(t["slug"]) == args.topic_id]
    if not matches:
        raise AutomationError(f"No se encontró el tema '{args.topic_id}' en topic_backlog.json")
    res = build_reel_mp4(matches[0], config, site_dir, scene_seconds=float(args.scene_seconds))
    print(
        f"[OK] Reel generado: {res.output_path} | {res.duration_seconds}s | "
        f"{res.size_bytes // 1024} KB | URL: {res.public_url} | Audio propio: {'Sí' if res.used_custom_audio else 'Sintético'}"
    )
    return 0


def _cmd_test_meta(args: argparse.Namespace) -> int:
    config = load_config(Path(args.config_dir).expanduser())
    res = test_meta_connection(config)
    print(f"[OK] Meta Graph API {res['graph_api_version']}")
    print(f"[OK] Facebook Page: {res['page_name']} (ID: {res['page_id']}) | Page Token resuelto: {'Sí' if res['page_access_token_resolved'] else 'No'}")
    print(f"[OK] Instagram Business: @{res['ig_username']} (ID: {res['ig_user_id']}, vinculado a Page: {res['page_linked_ig_id'] or 'N/A'})")
    limit_data = res.get("ig_publishing_limit") or {}
    print(f"[OK] Cuota publicación IG 24h: {json.dumps(limit_data, ensure_ascii=False)}")
    return 0


def _cmd_weekly_report(args: argparse.Namespace) -> int:
    report_dt = _parse_date(args.date)
    config = load_config(Path(args.config_dir).expanduser())
    metrics_path = Path(args.metrics).expanduser()
    out_dir = Path(args.out_dir).expanduser()

    summary, md_path, json_path = generate_weekly_report(metrics_path, config, report_dt, out_dir)
    print(
        f"Reporte semanal generado ({summary.period_label}) | "
        f"Show-up: {summary.show_up_pct}% | MD: {md_path} | JSON: {json_path}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m automation.cli",
        description="Motor de automatización orgánica para estudio presencial de spinning (clubspinning.online).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Valida código, configuraciones, plantillas y secretos.")
    p_val.add_argument("--workspace", default=".", help="Ruta raíz del proyecto.")
    p_val.add_argument("--config-dir", default="config", help="Directorio de archivos config/*.json.")
    p_val.add_argument("--strict-secrets", action="store_true", help="Escaneo estricto incluyendo .env.")

    p_run = sub.add_parser("run-cycle", help="Ejecuta el ciclo diario/periódico con idempotencia.")
    p_run.add_argument("--date", default=None, help="Fecha objetivo YYYY-MM-DD (por defecto hoy).")
    p_run.add_argument("--channel", default="all", choices=["all", "wp", "ig", "fb"], help="Canal a ejecutar.")
    mode_grp = p_run.add_mutually_exclusive_group()
    mode_grp.add_argument("--dry-run", action="store_true", help="Modo simulación local sin red (por defecto).")
    mode_grp.add_argument("--live", action="store_true", help="Publicación real protegida por ALLOW_LIVE_PUBLISH=true.")
    p_run.add_argument(
        "--web-target",
        default="wp",
        choices=["wp", "pages"],
        help="Destino web para artículos cada 2–3 días: 'pages' (Cloudflare Pages HTML) o 'wp' (WordPress REST).",
    )
    p_run.add_argument("--site-dir", default="site", help="Directorio de salida del sitio estático (--web-target pages).")
    p_run.add_argument("--out-dir", default="outbox", help="Directorio de salida de entregables y payloads.")
    p_run.add_argument("--state-file", default="state/cadence_state.json", help="Archivo de estado idempotente.")
    p_run.add_argument("--config-dir", default="config", help="Directorio de configuración.")
    p_run.add_argument("--data-dir", default="data", help="Directorio de topic_backlog.json y métricas.")
    p_run.add_argument("--templates-dir", default="templates", help="Directorio de plantillas.")
    p_run.add_argument("--include-kpi", action="store_true", help="Incluir tarea KPI semanal si toca hoy.")

    p_sim = sub.add_parser("simulate", help="Simula N días aislados en --out-dir sin tocar estado productivo.")
    p_sim.add_argument("--start-date", default="2026-11-24", help="Fecha inicial YYYY-MM-DD.")
    p_sim.add_argument("--days", type=int, default=7, help="Número de días a simular.")
    p_sim.add_argument(
        "--web-target",
        default="wp",
        choices=["wp", "pages"],
        help="Destino web en simulación: 'pages' (HTML estático) o 'wp' (WordPress REST).",
    )
    p_sim.add_argument("--site-dir", default=None, help="Directorio estático opcional durante simulación.")
    p_sim.add_argument("--out-dir", default="outbox/simulation", help="Directorio aislado para simulación.")
    p_sim.add_argument("--config-dir", default="config", help="Directorio de configuración.")
    p_sim.add_argument("--data-dir", default="data", help="Directorio de datos.")
    p_sim.add_argument("--templates-dir", default="templates", help="Directorio de plantillas.")

    p_build = sub.add_parser(
        "build-site",
        help="Genera artículos HTML estáticos, /blog/index.html, sitemap.xml, robots.txt y _headers para Cloudflare Pages.",
    )
    p_build.add_argument("--date", default=None, help="Fecha de publicación YYYY-MM-DD (por defecto hoy).")
    p_build.add_argument("--site-dir", default="site", help="Directorio raíz del sitio estático (Build output dir).")
    p_build.add_argument("--topics", type=int, default=None, help="Número máximo de temas del backlog a generar.")
    p_build.add_argument("--topic-id", default=None, help="ID puntual de tema a generar (ej. spin-001).")
    p_build.add_argument("--config-dir", default="config", help="Directorio de configuración.")
    p_build.add_argument("--data-dir", default="data", help="Directorio de datos.")
    p_build.add_argument("--templates-dir", default="templates", help="Directorio de plantillas.")

    p_pages = sub.add_parser(
        "publish-pages",
        help="Genera el artículo programado del día en site/ y (en --live) hace git commit/push a GitHub -> Cloudflare Pages.",
    )
    p_pages.add_argument("--date", default=None, help="Fecha objetivo YYYY-MM-DD (por defecto hoy).")
    pages_mode = p_pages.add_mutually_exclusive_group()
    pages_mode.add_argument("--dry-run", action="store_true", help="Construye HTML local sin ejecutar git push (por defecto).")
    pages_mode.add_argument("--live", action="store_true", help="Construye HTML y ejecuta git push protegido por ALLOW_LIVE_PUBLISH=true.")
    p_pages.add_argument("--site-dir", default="site", help="Directorio del sitio estático para Cloudflare Pages.")
    p_pages.add_argument("--out-dir", default="outbox", help="Directorio de salida de logs y payloads.")
    p_pages.add_argument("--state-file", default="state/cadence_state.json", help="Archivo de estado idempotente.")
    p_pages.add_argument("--config-dir", default="config", help="Directorio de configuración.")
    p_pages.add_argument("--data-dir", default="data", help="Directorio de datos.")
    p_pages.add_argument("--templates-dir", default="templates", help="Directorio de plantillas.")

    p_reel = sub.add_parser(
        "build-reel",
        help="Genera un video MP4 vertical 1080x1920 para Instagram Reels en site/media-preview/<slug>-reel.mp4.",
    )
    p_reel.add_argument("--topic-id", required=True, help="ID o slug del tema en topic_backlog.json (ej. spin-001).")
    p_reel.add_argument("--site-dir", default="site", help="Directorio del sitio estático (contiene las fotos reales).")
    p_reel.add_argument("--scene-seconds", type=float, default=4.5, help="Duración en segundos por escena (4 escenas).")
    p_reel.add_argument("--config-dir", default="config", help="Directorio de configuración.")
    p_reel.add_argument("--data-dir", default="data", help="Directorio de datos.")

    p_meta = sub.add_parser(
        "test-meta",
        help="Prueba en modo solo lectura la conexión de .env con Facebook Page e Instagram Business (Graph API v25.0).",
    )
    p_meta.add_argument("--config-dir", default="config", help="Directorio de configuración.")

    p_kpi = sub.add_parser("weekly-report", help="Genera el reporte semanal de KPIs y conversión a estudio físico.")
    p_kpi.add_argument("--metrics", default="data/sample_metrics.json", help="Archivo JSON de métricas.")
    p_kpi.add_argument("--date", default=None, help="Fecha del reporte YYYY-MM-DD.")
    p_kpi.add_argument("--out-dir", default="outbox", help="Directorio de salida.")
    p_kpi.add_argument("--config-dir", default="config", help="Directorio de configuración.")
    p_kpi.add_argument("--dry-run", action="store_true", help="Modo seguro local (por defecto).")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _reconfigure_stdio_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            return _cmd_validate(args)
        if args.command == "run-cycle":
            return _cmd_run_cycle(args)
        if args.command == "simulate":
            return _cmd_simulate(args)
        if args.command == "build-site":
            return _cmd_build_site(args)
        if args.command == "publish-pages":
            return _cmd_publish_pages(args)
        if args.command == "build-reel":
            return _cmd_build_reel(args)
        if args.command == "test-meta":
            return _cmd_test_meta(args)
        if args.command == "weekly-report":
            return _cmd_weekly_report(args)
        parser.print_help()
        return 2
    except (AutomationError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
