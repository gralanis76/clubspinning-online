"""Cálculo y generación de reportes semanales de KPIs y conversión al estudio físico (stdlib-only)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
import json
import math
from pathlib import Path
from typing import Any, Mapping

from automation import AutomationError
from automation.cadence_engine import atomic_write_text
from automation.config_loader import AppConfig, StudioConfig


class MetricsError(AutomationError, ValueError):
    """Error al leer o validar métricas semanales."""


@dataclass(frozen=True)
class KpiSummary:
    report_date: str
    period_label: str
    reach: int
    sends: int
    saves: int
    sends_per_reach_pct: float
    saves_per_reach_pct: float
    dm_keyword_total: int
    dm_trial_inquiries: int
    booked_first_rides: int
    attended_first_rides: int
    show_up_pct: float
    studio_conversions: int
    studio_occupancy_pct: float
    fb_reach: int
    fb_blog_clicks: int
    fb_event_responses: int
    wp_articles_published: int
    wp_organic_sessions: int
    wp_whatsapp_or_booking_clicks: int
    wp_conversion_pct: float
    wp_top_slug: str
    recommendations: list[str]


def _non_neg_int(val: Any, name: str) -> int:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0:
        raise MetricsError(f"Métrica '{name}' debe ser numérica finita no negativa, recibido: {val!r}")
    return int(val)


def _non_neg_float(val: Any, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0:
        raise MetricsError(f"Métrica '{name}' debe ser numérica finita no negativa, recibido: {val!r}")
    return float(val)


def _require_dict_section(data: Mapping[str, Any], key: str, prefix: str = "") -> dict[str, Any]:
    val = data.get(key)
    if val is None:
        return {}
    if not isinstance(val, dict):
        label = f"{prefix}.{key}" if prefix else key
        raise MetricsError(f"Sección '{label}' en métricas debe ser un objeto JSON, recibido: {type(val).__name__}")
    return val


def _safe_pct(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100.0, 2)


def load_metrics(metrics_path: Path) -> dict[str, Any]:
    """Carga data/sample_metrics.json (o formato plano/totals equivalente) validando números no negativos."""
    path = Path(metrics_path)
    if not path.exists():
        raise MetricsError(f"Archivo de métricas no encontrado: '{path}'")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MetricsError(f"No se pudo parsear '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise MetricsError(f"La raíz de '{path}' debe ser un objeto JSON")

    # Validar secciones esperadas si es el esquema enriquecido
    if "instagram" in data:
        ig = _require_dict_section(data, "instagram")
        _non_neg_int(ig.get("alcance_total", 0), "instagram.alcance_total")
        _non_neg_int(ig.get("sends_dm_compartidos", 0), "instagram.sends_dm_compartidos")
        _non_neg_int(ig.get("guardados", 0), "instagram.guardados")
        kw_map = _require_dict_section(ig, "mensajes_dm_palabra_clave", "instagram")
        for k, v in kw_map.items():
            _non_neg_int(v, f"instagram.mensajes_dm_palabra_clave.{k}")
    if "facebook" in data:
        fb = _require_dict_section(data, "facebook")
        _non_neg_int(fb.get("alcance_total", 0), "facebook.alcance_total")
        _non_neg_int(fb.get("clics_enlace_blog", 0), "facebook.clics_enlace_blog")
        _non_neg_int(fb.get("respuestas_eventos", 0), "facebook.respuestas_eventos")
    if "estudio_fisico" in data:
        est = _require_dict_section(data, "estudio_fisico")
        _non_neg_int(est.get("consultas_clase_prueba", 0), "estudio_fisico.consultas_clase_prueba")
        _non_neg_int(est.get("clases_prueba_agendadas", 0), "estudio_fisico.clases_prueba_agendadas")
        _non_neg_int(est.get("asistencias_reales_show_up", 0), "estudio_fisico.asistencias_reales_show_up")
        _non_neg_float(est.get("ocupacion_promedio_bicis_pct", 0.0), "estudio_fisico.ocupacion_promedio_bicis_pct")
    if "wordpress" in data:
        wp = _require_dict_section(data, "wordpress")
        _non_neg_int(wp.get("sesiones_organicas", 0), "wordpress.sesiones_organicas")
        _non_neg_int(wp.get("clics_cta_whatsapp", 0), "wordpress.clics_cta_whatsapp")
        _non_neg_int(wp.get("clics_cta_reserva", 0), "wordpress.clics_cta_reserva")
    if "objetivos_referencia" in data:
        _require_dict_section(data, "objetivos_referencia")
    if "totals" in data:
        _require_dict_section(data, "totals")
    return data


def compute_kpi_summary(metrics: dict[str, Any], report_date: date) -> KpiSummary:
    """Calcula ratios clave de crecimiento orgánico y conversión a estudio presencial."""
    if "instagram" in metrics:
        ig = _require_dict_section(metrics, "instagram")
        fb = _require_dict_section(metrics, "facebook")
        wp = _require_dict_section(metrics, "wordpress")
        est = _require_dict_section(metrics, "estudio_fisico")
        obj = _require_dict_section(metrics, "objetivos_referencia")

        start_lbl = str(metrics.get("semana_inicio") or report_date.isoformat())
        end_lbl = str(metrics.get("semana_fin") or report_date.isoformat())
        period_label = f"{start_lbl} a {end_lbl}"

        reach = _non_neg_int(ig.get("alcance_total", 0), "alcance_total")
        sends = _non_neg_int(ig.get("sends_dm_compartidos", 0), "sends_dm_compartidos")
        saves = _non_neg_int(ig.get("guardados", 0), "guardados")
        kw_map = _require_dict_section(ig, "mensajes_dm_palabra_clave", "instagram")
        dm_kw_total = sum(_non_neg_int(v, f"mensajes_dm_palabra_clave.{k}") for k, v in kw_map.items())

        fb_reach = _non_neg_int(fb.get("alcance_total", 0), "facebook.alcance_total")
        fb_clicks = _non_neg_int(fb.get("clics_enlace_blog", 0), "facebook.clics_enlace_blog")
        fb_events = _non_neg_int(fb.get("respuestas_eventos", 0), "facebook.respuestas_eventos")

        wp_articles = _non_neg_int(wp.get("articulos_publicados", 0), "wordpress.articulos_publicados")
        wp_sessions = _non_neg_int(wp.get("sesiones_organicas", 0), "wordpress.sesiones_organicas")
        wp_cta = _non_neg_int(wp.get("clics_cta_whatsapp", 0), "wordpress.clics_cta_whatsapp") + _non_neg_int(
            wp.get("clics_cta_reserva", 0), "wordpress.clics_cta_reserva"
        )
        wp_top_slug = str(wp.get("top_articulo_slug") or "ajuste-bici-primera-clase-spinning")

        dm_inquiries = _non_neg_int(est.get("consultas_clase_prueba", dm_kw_total), "consultas_clase_prueba")
        booked = _non_neg_int(est.get("clases_prueba_agendadas", 0), "clases_prueba_agendadas")
        attended = _non_neg_int(est.get("asistencias_reales_show_up", 0), "asistencias_reales_show_up")
        conversions = _non_neg_int(est.get("conversiones_paquete_membresia", 0), "conversiones_paquete_membresia")
        occupancy = _non_neg_float(est.get("ocupacion_promedio_bicis_pct", 0.0), "ocupacion_promedio_bicis_pct")
    else:
        totals_raw = metrics.get("totals")
        if totals_raw is not None and not isinstance(totals_raw, dict):
            raise MetricsError(f"Sección 'totals' en métricas debe ser un objeto JSON, recibido: {type(totals_raw).__name__}")
        totals = totals_raw if isinstance(totals_raw, dict) else metrics
        period_label = str(metrics.get("period") or report_date.isoformat())
        obj = _require_dict_section(metrics, "objetivos_referencia")
        reach = _non_neg_int(totals.get("reach", 0), "reach")
        sends = _non_neg_int(totals.get("sends", 0), "sends")
        saves = _non_neg_int(totals.get("saves", 0), "saves")
        dm_kw_total = _non_neg_int(totals.get("dm_trial_inquiries", 0), "dm_trial_inquiries")
        fb_reach = _non_neg_int(totals.get("fb_reach", 0), "fb_reach")
        fb_clicks = _non_neg_int(totals.get("fb_blog_clicks", 0), "fb_blog_clicks")
        fb_events = _non_neg_int(totals.get("fb_event_responses", 0), "fb_event_responses")
        wp_articles = _non_neg_int(totals.get("wp_articles_published", 0), "wp_articles_published")
        wp_sessions = _non_neg_int(totals.get("wp_organic_sessions", 0), "wp_organic_sessions")
        wp_cta = _non_neg_int(totals.get("wp_whatsapp_or_booking_clicks", 0), "wp_whatsapp_or_booking_clicks")
        wp_top_slug = str(totals.get("wp_top_slug") or "ajuste-bici-primera-clase-spinning")
        dm_inquiries = _non_neg_int(totals.get("dm_trial_inquiries", 0), "dm_trial_inquiries")
        booked = _non_neg_int(totals.get("booked_first_rides", 0), "booked_first_rides")
        attended = _non_neg_int(totals.get("attended_first_rides", 0), "attended_first_rides")
        conversions = _non_neg_int(totals.get("studio_conversions", 0), "studio_conversions")
        occupancy = _non_neg_float(totals.get("studio_occupancy_pct", 0.0), "studio_occupancy_pct")

    sends_pct = _safe_pct(sends, reach)
    saves_pct = _safe_pct(saves, reach)
    show_up_pct = _safe_pct(attended, booked)
    wp_conv_pct = _safe_pct(wp_cta, wp_sessions)

    min_sends = _non_neg_float(obj.get("ig_sends_per_reach_min_pct", 2.5), "objetivos_referencia.ig_sends_per_reach_min_pct")
    min_saves = _non_neg_float(obj.get("ig_saves_per_reach_min_pct", 3.5), "objetivos_referencia.ig_saves_per_reach_min_pct")
    min_show_up = _non_neg_float(obj.get("estudio_show_up_min_pct", 75.0), "objetivos_referencia.estudio_show_up_min_pct")
    min_wp_art = _non_neg_int(obj.get("wp_articulos_semana_min", 2), "objetivos_referencia.wp_articulos_semana_min")

    recs: list[str] = []
    if sends_pct < min_sends:
        recs.append(
            f"Sends/Reach ({sends_pct}%) está bajo la meta ({min_sends}%): producir Reels de reto 'Invita a tu dupla' y carruseles altamente compartibles."
        )
    if saves_pct < min_saves:
        recs.append(
            f"Saves/Reach ({saves_pct}%) está bajo la meta ({min_saves}%): reforzar guías guardables de ajuste de bici, cadencia y zonas cardíacas."
        )
    if dm_inquiries < 10 or booked < 5:
        recs.append(
            "Volumen bajo de consultas/reservas de prueba: incluir palabra clave DM (PRUEBA, HORARIOS, BICI) en los primeros 3 segundos de Reels y Stories."
        )
    if show_up_pct < min_show_up:
        recs.append(
            f"Show-up % ({show_up_pct}%) debajo de {min_show_up}%: activar recordatorio por WhatsApp 4 h antes con ubicación exacta y llegada 15 min antes."
        )
    if wp_articles_published_below(wp_articles, min_wp_art):
        recs.append(
            f"WordPress publicó {wp_articles} artículos (< mínimo {min_wp_art}/semana): verificar ejecución del cron cada 2–3 días."
        )
    if wp_conv_pct < 2.5:
        recs.append(
            f"Conversión de sesiones WordPress a CTA ({wp_conv_pct}%) es baja: mover botón de WhatsApp y reserva de primera rodada sobre el primer pliegue."
        )
    if not recs:
        recs.append(
            f"Todas las metas principales superadas (Sends/Reach {sends_pct}%, Saves/Reach {saves_pct}%, Show-up {show_up_pct}%): escalar contenido alrededor de '{wp_top_slug}' e invitar a socios activos a traer dupla."
        )

    return KpiSummary(
        report_date=report_date.isoformat(),
        period_label=period_label,
        reach=reach,
        sends=sends,
        saves=saves,
        sends_per_reach_pct=sends_pct,
        saves_per_reach_pct=saves_pct,
        dm_keyword_total=dm_kw_total,
        dm_trial_inquiries=dm_inquiries,
        booked_first_rides=booked,
        attended_first_rides=attended,
        show_up_pct=show_up_pct,
        studio_conversions=conversions,
        studio_occupancy_pct=occupancy,
        fb_reach=fb_reach,
        fb_blog_clicks=fb_clicks,
        fb_event_responses=fb_events,
        wp_articles_published=wp_articles,
        wp_organic_sessions=wp_sessions,
        wp_whatsapp_or_booking_clicks=wp_cta,
        wp_conversion_pct=wp_conv_pct,
        wp_top_slug=wp_top_slug,
        recommendations=recs,
    )


def wp_articles_published_below(published: int, minimum: int) -> bool:
    return published < minimum


def render_weekly_report_md(summary: KpiSummary, studio: StudioConfig) -> str:
    """Genera el tablero semanal en Markdown en español con métricas de estudio físico."""
    recs_md = "\n".join(f"- {item}" for item in summary.recommendations)
    return (
        f"# Reporte Semanal de KPIs y Conversión Presencial — {studio.nombre}\n\n"
        f"- **Fecha de emisión:** {summary.report_date}\n"
        f"- **Periodo evaluado:** {summary.period_label}\n"
        f"- **Estudio presencial:** {studio.colonia}, {studio.ciudad} ({studio.capacidad_bicis} bicis)\n\n"
        "## 1. Tablero Ejecutivo (Redes Sociales, Blog y Sala Física)\n\n"
        "| Embudo / KPI | Resultado | Detalle |\n"
        "|---|---|---|\n"
        f"| **Sends/Reach** (Instagram) | **{summary.sends_per_reach_pct}%** | {summary.sends} envíos / {summary.reach} alcance |\n"
        f"| **Saves/Reach** (Instagram) | **{summary.saves_per_reach_pct}%** | {summary.saves} guardados / {summary.reach} alcance |\n"
        f"| **DM Trial Inquiries** (Consultas prueba / palabras clave) | **{summary.dm_trial_inquiries}** | {summary.dm_keyword_total} mensajes automáticos por keyword |\n"
        f"| **Booked First Rides** (Clases prueba agendadas) | **{summary.booked_first_rides}** | Turnos reservados para primera rodada |\n"
        f"| **Show-up %** (Asistencia presencial real) | **{summary.show_up_pct}%** | {summary.attended_first_rides} asistencias / {summary.booked_first_rides} agendadas |\n"
        f"| **Conversiones y Ocupación** | **{summary.studio_conversions} altas** | {summary.studio_occupancy_pct}% ocupación promedio de bicis |\n"
        f"| **WP Organic Sessions -> WhatsApp/Reserva** | **{summary.wp_organic_sessions} -> {summary.wp_whatsapp_or_booking_clicks} ({summary.wp_conversion_pct}%)** | {summary.wp_articles_published} artículos publicados; top: `{summary.wp_top_slug}` |\n"
        f"| **Facebook Alcance y Tráfico** | **{summary.fb_reach} alcance** | {summary.fb_blog_clicks} clics al blog / {summary.fb_event_responses} respuestas a eventos |\n\n"
        "## 2. Embudo hacia el Estudio Físico\n\n"
        f"1. Descubrimiento local (`Reach IG + FB`): **{summary.reach + summary.fb_reach}** personas alcanzadas.\n"
        f"2. Intención activa (`DM Trial Inquiries` + `WP Clics CTA`): **{summary.dm_trial_inquiries + summary.wp_whatsapp_or_booking_clicks}** interacciones.\n"
        f"3. Reserva confirmada (`Booked First Rides`): **{summary.booked_first_rides}** bicis apartadas.\n"
        f"4. Asistencia presencial (`Show-up %`): **{summary.attended_first_rides}** personas rodaron en sala (**{summary.show_up_pct}%**).\n\n"
        "## 3. Plan de Acción Priorizado (Próximos 7 Días)\n\n"
        f"{recs_md}\n"
    )


def generate_weekly_report(
    metrics_path: Path,
    config: AppConfig,
    report_date: date,
    out_dir: Path,
) -> tuple[KpiSummary, Path, Path]:
    """Carga métricas, calcula resumen y escribe reportes Markdown + JSON atómicamente."""
    metrics = load_metrics(metrics_path)
    summary = compute_kpi_summary(metrics, report_date)
    md_text = render_weekly_report_md(summary, config.studio)

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    md_path = out_path / f"weekly_kpi_{report_date.isoformat()}.md"
    json_path = out_path / f"weekly_kpi_{report_date.isoformat()}.json"

    atomic_write_text(md_path, md_text, encoding="utf-8")
    atomic_write_text(
        json_path,
        json.dumps(asdict(summary), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return summary, md_path, json_path


__all__ = [
    "KpiSummary",
    "MetricsError",
    "compute_kpi_summary",
    "generate_weekly_report",
    "load_metrics",
    "render_weekly_report_md",
]
