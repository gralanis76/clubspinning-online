"""Renderizado de plantillas, generación de entregables y validación de restricciones Meta/WordPress."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import time
from typing import Any, Mapping
import urllib.parse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from automation import AutomationError
from automation.cadence_engine import ScheduledTask, WEEKDAY_NAMES_ES
from automation.config_loader import AppConfig, is_safe_identifier


class TemplateRenderError(AutomationError, ValueError):
    """Error al cargar o renderizar una plantilla {{variable_name}}."""


class PlatformConstraintError(AutomationError, ValueError):
    """Violación de límites o contratos de WordPress REST API o Meta Graph API."""


TOKEN_RE = re.compile(r"\{\{([a-zA-Z0-9_]+)\}\}")
LEAKED_TOKEN_RE = re.compile(r"\{\{[^}]*\}\}")
STUB_RE = re.compile(
    r"(?:\b(?:TBD|TODO|FIXME|XXX)\b|(?i:\[(?:COMPLETAR|INSERTAR|PLACEHOLDER)\]))"
)
CAPTION_BLOCK_RE = re.compile(r"<!--\s*CAPTION_START\s*-->(.*?)<!--\s*CAPTION_END\s*-->", re.DOTALL)
HASHTAG_RE = re.compile(r"(?<!\w)#[^\s#]+")
MENTION_RE = re.compile(r"(?<!\w)@[A-Za-z0-9_.]+")


@dataclass
class Deliverable:
    task: ScheduledTask
    channel: str
    slot: str
    title: str
    slug: str
    preview_markdown: str
    html_body: str | None = None
    svg_infographic: str | None = None
    api_payload: dict[str, Any] = field(default_factory=dict)
    utm_url: str = ""
    content_hash: str = ""


def load_backlog(data_dir: Path) -> list[dict[str, Any]]:
    """Carga data/topic_backlog.json y devuelve la lista normalizada de temas."""
    backlog_path = Path(data_dir) / "topic_backlog.json"
    if not backlog_path.exists():
        raise TemplateRenderError(f"No se encontró el archivo de temas: '{backlog_path}'")
    try:
        raw = json.loads(backlog_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TemplateRenderError(f"Error al leer '{backlog_path}': {exc}") from exc

    if isinstance(raw, dict) and isinstance(raw.get("topics"), list):
        topics = raw["topics"]
    elif isinstance(raw, list):
        topics = raw
    else:
        raise TemplateRenderError(f"Formato inválido en '{backlog_path}': se esperaba objeto con 'topics'")

    if not topics:
        raise TemplateRenderError(f"'{backlog_path}' no contiene temas")
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(topics, start=1):
        if not isinstance(item, Mapping):
            raise TemplateRenderError(f"Tema #{idx} en '{backlog_path}' debe ser un objeto JSON")
        for req_key in ("id", "slug", "cluster"):
            val = item.get(req_key)
            if not isinstance(val, str) or not val.strip():
                raise TemplateRenderError(
                    f"Tema #{idx} en '{backlog_path}' requiere clave '{req_key}' como cadena no vacía"
                )
        slug_val = str(item["slug"])
        if not is_safe_identifier(slug_val):
            raise TemplateRenderError(
                f"Tema #{idx} en '{backlog_path}' contiene 'slug' inseguro o inválido: {slug_val!r}"
            )
        normalized.append(dict(item))
    return normalized


def build_utm_url(
    base_url: str,
    path_or_slug: str | None,
    source: str,
    medium: str,
    campaign: str,
    content: str | None = None,
) -> str:
    """Construye una URL HTTPS limpia con parámetros UTM sin sobrescribir parámetros previos."""
    base = base_url.strip()
    if path_or_slug:
        cleaned_slug = path_or_slug.strip().strip("/")
        if cleaned_slug:
            split_base = urllib.parse.urlsplit(base)
            joined_path = split_base.path.rstrip("/") + f"/{cleaned_slug}/"
            base = urllib.parse.urlunsplit(
                (split_base.scheme, split_base.netloc, joined_path, split_base.query, split_base.fragment)
            )
    parts = urllib.parse.urlsplit(base)
    query_items = dict(urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
    query_items["utm_source"] = source
    query_items["utm_medium"] = medium
    query_items["utm_campaign"] = campaign
    if content:
        query_items["utm_content"] = content
    encoded_query = urllib.parse.urlencode(query_items)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, encoded_query, parts.fragment))


def render_template_text(
    template_text: str,
    context: Mapping[str, Any],
    *,
    escape_html: bool = False,
) -> str:
    """Reemplaza tokens planos {{key}} validando estrictamente que ninguno falte ni queden stubs."""
    required_keys = TOKEN_RE.findall(template_text)
    missing = sorted({k for k in required_keys if k not in context or context[k] is None})
    if missing:
        raise TemplateRenderError(f"Faltan variables requeridas en plantilla: {', '.join(missing)}")

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        val_str = str(context[key])
        if escape_html:
            return html.escape(val_str, quote=True)
        return val_str

    rendered = TOKEN_RE.sub(_replace, template_text)
    leaked = LEAKED_TOKEN_RE.findall(rendered)
    if leaked:
        raise TemplateRenderError(f"Tokens sin resolver tras renderizar: {', '.join(leaked)}")
    stub_hits = STUB_RE.findall(rendered)
    if stub_hits:
        raise TemplateRenderError(f"Marcadores incompletos prohibidos tras renderizar: {', '.join(stub_hits)}")
    return rendered


def _apply_emphasis_html(text: str) -> str:
    tokens: list[dict[str, Any]] = []
    pos = 0
    for m in re.finditer(r"\*+", text):
        if m.start() > pos:
            tokens.append({"type": "text", "val": text[pos : m.start()]})
        start, end = m.start(), m.end()
        before_ch = text[start - 1] if start > 0 else ""
        after_ch = text[end] if end < len(text) else ""
        tokens.append(
            {
                "type": "stars",
                "count": end - start,
                "can_open": bool(after_ch and not after_ch.isspace()),
                "can_close": bool(before_ch and not before_ch.isspace()),
                "before": [],
                "after": [],
            }
        )
        pos = end
    if pos < len(text):
        tokens.append({"type": "text", "val": text[pos:]})

    for i, closer in enumerate(tokens):
        if closer["type"] != "stars":
            continue
        while closer["count"] > 0 and closer["can_close"]:
            match_idx = -1
            for j in range(i - 1, -1, -1):
                opener = tokens[j]
                if opener["type"] == "stars" and opener["count"] > 0 and opener["can_open"]:
                    has_content = any(
                        (tokens[k]["type"] == "text" and tokens[k]["val"])
                        or (
                            tokens[k]["type"] == "stars"
                            and (tokens[k]["count"] > 0 or tokens[k]["before"] or tokens[k]["after"])
                        )
                        for k in range(j + 1, i)
                    )
                    if has_content:
                        match_idx = j
                        break
            if match_idx == -1:
                break
            opener = tokens[match_idx]
            if opener["count"] % 2 == 1 and closer["count"] % 2 == 1:
                use = 1
            elif opener["count"] >= 2 and closer["count"] >= 2:
                use = 2
            else:
                use = 1
            open_tag, close_tag = ("<strong>", "</strong>") if use == 2 else ("<em>", "</em>")
            opener["after"].insert(0, open_tag)
            closer["before"].append(close_tag)
            opener["count"] -= use
            closer["count"] -= use
            for k in range(match_idx + 1, i):
                if tokens[k]["type"] == "stars":
                    tokens[k]["can_open"] = False

    parts: list[str] = []
    for tok in tokens:
        if tok["type"] == "text":
            parts.append(tok["val"])
        else:
            parts.extend(tok["before"])
            if tok["count"] > 0:
                parts.append("*" * tok["count"])
            parts.extend(tok["after"])
    return "".join(parts)


def _format_inline_segment(segment: str) -> str:
    marker = "__MKT_SEG_CODE"
    while marker in segment:
        marker += "_"
    seg_codes: dict[str, str] = {}

    def _store_seg_code(m: re.Match[str]) -> str:
        tok = f"\x00{marker}_{len(seg_codes)}\x00"
        seg_codes[tok] = f"<code>{m.group(1)}</code>"
        return tok

    cleaned = re.sub(r"`([^`]+)`", _store_seg_code, segment)
    cleaned = _apply_emphasis_html(cleaned)
    for tok, code_html in seg_codes.items():
        cleaned = cleaned.replace(tok, code_html)
    return cleaned


def _inline_md_to_html(escaped_text: str) -> str:
    marker_base = "__MKT_PH"
    while marker_base in escaped_text:
        marker_base += "_"

    code_map: dict[str, str] = {}
    link_map: dict[str, str] = {}

    def _extract_code_or_link(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            token = f"\x00{marker_base}_C{len(code_map)}\x00"
            code_map[token] = f"<code>{match.group(1)}</code>"
            return token
        token = f"\x00{marker_base}_L{len(link_map)}\x00"
        label_html = _format_inline_segment(match.group(2))
        raw_url = html.unescape(match.group(3))
        safe_href = html.escape(raw_url, quote=True)
        link_map[token] = f'<a href="{safe_href}" rel="noopener noreferrer">{label_html}</a>'
        return token

    # Extraer `code` y [label](https?://...) de izquierda a derecha antes de bold/italic
    text = re.sub(
        r"`([^`]+)`|\[([^\]]+)\]\((https?://[^)\s]+)\)",
        _extract_code_or_link,
        escaped_text,
    )
    text = _apply_emphasis_html(text)
    for token, link_html in link_map.items():
        text = text.replace(token, link_html)
    for token, code_html in code_map.items():
        text = text.replace(token, code_html)
    return text


def _is_pipe_table_row(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.endswith("|") and len(s) >= 3


def _split_pipe_table_cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip()[1:-1].split("|")]


def _is_pipe_table_separator(line: str) -> bool:
    if not _is_pipe_table_row(line):
        return False
    cells = _split_pipe_table_cells(line)
    return bool(cells) and all(bool(re.fullmatch(r":?-{1,}:?", cell)) for cell in cells)


def markdown_to_basic_html(md_text: str) -> str:
    """Convierte Markdown básico a HTML seguro usando únicamente stdlib."""
    lines = md_text.splitlines()
    blocks: list[str] = []
    in_ul = False
    in_ol = False

    def _close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            blocks.append("</ul>")
            in_ul = False
        if in_ol:
            blocks.append("</ol>")
            in_ol = False

    idx = 0
    while idx < len(lines):
        stripped = lines[idx].strip()
        if not stripped:
            _close_lists()
            idx += 1
            continue

        if (
            idx + 1 < len(lines)
            and _is_pipe_table_row(stripped)
            and _is_pipe_table_separator(lines[idx + 1])
        ):
            _close_lists()
            headers = _split_pipe_table_cells(stripped)
            th_html = "".join(
                f"<th>{_inline_md_to_html(html.escape(cell, quote=False))}</th>" for cell in headers
            )
            table_parts = [f"<table><thead><tr>{th_html}</tr></thead>"]
            idx += 2
            body_rows: list[str] = []
            while (
                idx < len(lines)
                and _is_pipe_table_row(lines[idx])
                and not _is_pipe_table_separator(lines[idx])
            ):
                cells = _split_pipe_table_cells(lines[idx])
                td_html = "".join(
                    f"<td>{_inline_md_to_html(html.escape(cell, quote=False))}</td>" for cell in cells
                )
                body_rows.append(f"<tr>{td_html}</tr>")
                idx += 1
            if body_rows:
                table_parts.append(f"<tbody>{''.join(body_rows)}</tbody>")
            table_parts.append("</table>")
            blocks.append("".join(table_parts))
            continue

        escaped = html.escape(stripped, quote=False)
        if stripped.startswith("### "):
            _close_lists()
            blocks.append(f"<h3>{_inline_md_to_html(html.escape(stripped[4:].strip(), quote=False))}</h3>")
        elif stripped.startswith("## "):
            _close_lists()
            blocks.append(f"<h2>{_inline_md_to_html(html.escape(stripped[3:].strip(), quote=False))}</h2>")
        elif stripped.startswith("# "):
            _close_lists()
            blocks.append(f"<h1>{_inline_md_to_html(html.escape(stripped[2:].strip(), quote=False))}</h1>")
        elif stripped.startswith("- ") or stripped.startswith("* "):
            if in_ol:
                blocks.append("</ol>")
                in_ol = False
            if not in_ul:
                blocks.append("<ul>")
                in_ul = True
            item_html = _inline_md_to_html(html.escape(stripped[2:].strip(), quote=False))
            blocks.append(f"<li>{item_html}</li>")
        elif re.match(r"^\d+\.\s+", stripped):
            if in_ul:
                blocks.append("</ul>")
                in_ul = False
            if not in_ol:
                blocks.append("<ol>")
                in_ol = True
            item_txt = re.sub(r"^\d+\.\s+", "", stripped)
            blocks.append(f"<li>{_inline_md_to_html(html.escape(item_txt, quote=False))}</li>")
        elif stripped.startswith("> "):
            _close_lists()
            quote_html = _inline_md_to_html(html.escape(stripped[2:].strip(), quote=False))
            blocks.append(f"<blockquote><p>{quote_html}</p></blockquote>")
        elif stripped.startswith("<!--") and stripped.endswith("-->"):
            idx += 1
            continue
        else:
            _close_lists()
            blocks.append(f"<p>{_inline_md_to_html(escaped)}</p>")
        idx += 1

    _close_lists()
    return "\n".join(blocks)


def build_template_context(
    topic: Mapping[str, Any],
    config: AppConfig,
    *,
    run_date: str,
    channel: str = "wp",
    slot: str = "articulo_principal",
    idempotency_key: str = "",
) -> dict[str, str]:
    """Construye el diccionario plano completo {{token_name}} para renderizar cualquier plantilla de contenido."""
    studio = config.studio
    channels = config.channels
    dt = date.fromisoformat(run_date)
    weekday_es = WEEKDAY_NAMES_ES[dt.weekday()]

    try:
        slug = str(topic["slug"])
        dm_kw = str(topic.get("dm_keyword") or "PRUEBA").upper()
        dm_entry = studio.palabras_clave_dm.get(dm_kw) or next(iter(studio.palabras_clave_dm.values()))

        utm_medium = studio.utm_defaults.get("utm_medium", "organic")
        wp_source = studio.utm_defaults.get("wp_source", "wordpress")
        ig_source = studio.utm_defaults.get("ig_source", "instagram")
        fb_source = studio.utm_defaults.get("fb_source", "facebook")

        wp_post_url = f"{studio.url_blog.rstrip('/')}/{slug}/"
        utm_wp_url = build_utm_url(studio.url_reservas, None, wp_source, utm_medium, slug)
        utm_ig_url = build_utm_url(studio.url_reservas, None, ig_source, utm_medium, slug)
        utm_fb_url = build_utm_url(wp_post_url, None, fb_source, utm_medium, slug)
        utm_fb_evento_url = build_utm_url(studio.url_reservas, None, "facebook_event", utm_medium, slug)

        wa_text = f"Hola, quiero información de mi clase de prueba ({dm_kw}) desde {slug}"
        wa_parts = urllib.parse.urlsplit(studio.whatsapp_url_base)
        wa_query = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(wa_parts.query, keep_blank_values=True)
            if k != "text"
        ]
        wa_query.append(("text", wa_text))
        whatsapp_cta_url = urllib.parse.urlunsplit(
            (
                wa_parts.scheme,
                wa_parts.netloc,
                wa_parts.path,
                urllib.parse.urlencode(wa_query, quote_via=urllib.parse.quote),
                wa_parts.fragment,
            )
        )

        topic_tags = [str(h).strip() for h in (topic.get("hashtags_tema") or []) if str(h).strip()][:3]
        studio_tags = [str(h).strip() for h in studio.hashtags_locales if str(h).strip()][:4]
        combined_tags: list[str] = []
        for tag in topic_tags + studio_tags:
            if tag not in combined_tags:
                combined_tags.append(tag)

        ctx: dict[str, str] = {
            # Group A: Studio & DM
            "studio_nombre": studio.nombre,
            "studio_marca_corta": studio.marca_corta,
            "studio_sitio_web": studio.sitio_web,
            "studio_ciudad": studio.ciudad,
            "studio_colonia": studio.colonia,
            "studio_zona_influencia": studio.zona_influencia,
            "studio_direccion": studio.direccion,
            "studio_referencia": studio.referencia_ubicacion,
            "studio_horarios_resumen": studio.horarios.get("resumen", studio.horario),
            "studio_horarios_lv": studio.horarios.get("lunes_a_viernes", studio.horario),
            "studio_horarios_sab": studio.horarios.get("sabado", studio.horario),
            "studio_horarios_dom": studio.horarios.get("domingo", studio.horario),
            "studio_url_reservas": studio.url_reservas,
            "studio_url_horarios": studio.url_horarios,
            "studio_url_blog": studio.url_blog,
            "studio_whatsapp_e164": studio.whatsapp_e164,
            "studio_whatsapp_url": studio.whatsapp_url_base,
            "studio_ig_handle": studio.instagram_handle,
            "studio_fb_page": studio.facebook_page_name,
            "studio_capacidad_bicis": str(studio.capacidad_bicis),
            "studio_duracion_min": str(studio.duracion_clase_min),
            "studio_oferta_prueba": studio.oferta_primera_clase,
            "studio_requisitos_visita": studio.requisitos_primera_visita,
            "dm_keyword": dm_kw,
            "dm_respuesta_corta": str(dm_entry.get("respuesta_corta", "")),
            "dm_cta_siguiente_paso": str(dm_entry.get("cta_siguiente_paso", "")),
            # Group B: Topic base
            "topic_id": str(topic["id"]),
            "topic_slug": slug,
            "topic_cluster": str(topic["cluster"]),
            "topic_cluster_nombre": str(topic["cluster_nombre"]),
            "topic_titulo": str(topic["titulo"]),
            "topic_meta_description": str(topic["meta_description"]),
            "topic_keyword_principal": str(topic["palabra_clave_principal"]),
            "topic_keywords_secundarias": ", ".join(str(x) for x in topic.get("palabras_clave_secundarias", [])),
            "topic_resumen": str(topic["resumen_ejecutivo"]),
            "topic_introduccion": str(topic["introduccion"]),
            "topic_cta_local": str(topic["cta_estudio_local"]),
            "hashtags_combinados": " ".join(combined_tags),
            # Group C: Runtime & URLs
            "run_date": run_date,
            "run_weekday_es": weekday_es,
            "channel": channel,
            "slot": slot,
            "idempotency_key": idempotency_key or f"{run_date}:{channel}:{slot}",
            "wp_post_url": wp_post_url,
            "utm_wp_url": utm_wp_url,
            "utm_ig_url": utm_ig_url,
            "utm_fb_url": utm_fb_url,
            "utm_fb_evento_url": utm_fb_evento_url,
            "whatsapp_cta_url": whatsapp_cta_url,
            "wp_base_url": channels.wp_base_url,
            "wp_default_status": channels.wp_default_status,
            "meta_graph_api_version": channels.meta_graph_api_version,
            "cadence_resumen": "FB/IG diario | WordPress cada 2-3 días (Lun/Mié/Vie) | Reporte KPI domingos",
        }

        # Secciones (1..3)
        for idx, sec in enumerate(topic.get("secciones", []), start=1):
            ctx[f"seccion_{idx}_subtitulo"] = str(sec["subtitulo"])
            ctx[f"seccion_{idx}_contenido"] = str(sec["contenido"])
            ctx[f"seccion_{idx}_accion"] = str(sec["punto_accion"])

        # FAQ (1..3)
        for idx, qa in enumerate(topic.get("faq", []), start=1):
            ctx[f"faq_{idx}_pregunta"] = str(qa["pregunta"])
            ctx[f"faq_{idx}_respuesta"] = str(qa["respuesta"])

        # Infografía
        inf = topic.get("infografia") or {}
        if not isinstance(inf, Mapping):
            raise TemplateRenderError(f"Sección 'infografia' inválida en tema '{topic.get('id', '?')}'")
        ctx["infografia_titulo"] = str(inf.get("titulo", ""))
        ctx["infografia_subtitulo"] = str(inf.get("subtitulo", ""))
        ctx["infografia_metrica"] = str(inf.get("metrica_destacada", ""))
        ctx["infografia_alt_text"] = str(inf.get("alt_text", ""))
        ctx["infografia_archivo_svg"] = str(inf.get("archivo_svg_sugerido", f"infografia-{topic['id']}.svg"))
        ctx["infografia_imagen_url"] = str(inf.get("imagen_url_ejemplo", ""))
        for idx, paso in enumerate(inf.get("pasos", []), start=1):
            ctx[f"paso_{idx}_num"] = str(paso["numero"])
            ctx[f"paso_{idx}_titulo"] = str(paso["titulo"])
            ctx[f"paso_{idx}_det"] = str(paso["detalle"])

        # Video
        vid = topic.get("video") or {}
        if not isinstance(vid, Mapping):
            raise TemplateRenderError(f"Sección 'video' inválida en tema '{topic.get('id', '?')}'")
        ctx["video_titulo"] = str(vid.get("titulo", ""))
        ctx["video_plataforma"] = str(vid.get("plataforma_externa", ""))
        ctx["video_embed_url"] = str(vid.get("youtube_embed_url", ""))
        ctx["video_reel_url"] = str(vid.get("reel_video_url_ejemplo", ""))
        ctx["video_cover_url"] = str(vid.get("cover_url_ejemplo", ""))
        ctx["video_duracion_seg"] = str(vid.get("duracion_segundos", 30))
        ctx["video_hook_3s"] = str(vid.get("hook_3s", ""))
        ctx["video_musica_mood"] = str(vid.get("musica_mood", ""))
        for idx, esc in enumerate(vid.get("guion_escenas", []), start=1):
            ctx[f"escena_{idx}_tiempo"] = str(esc["tiempo"])
            ctx[f"escena_{idx}_visual"] = str(esc["visual"])
            ctx[f"escena_{idx}_audio"] = str(esc["audio_texto"])

        # Carousel (soporta dinámicamente 2..10 slides)
        car = topic.get("carousel") or {}
        if not isinstance(car, Mapping):
            raise TemplateRenderError(f"Sección 'carousel' inválida en tema '{topic.get('id', '?')}'")
        slides_raw = car.get("slides", [])
        if not isinstance(slides_raw, list):
            raise TemplateRenderError(f"Sección 'carousel.slides' inválida en tema '{topic.get('id', '?')}'")
        ctx["carousel_total_slides"] = str(car.get("total_slides", len(slides_raw)))
        slide_lines: list[str] = []
        for idx, slide in enumerate(slides_raw, start=1):
            if not isinstance(slide, Mapping):
                raise TemplateRenderError(f"Slide {idx} inválido en tema '{topic.get('id', '?')}'")
            enc = str(slide["encabezado"])
            cuerpo = str(slide["cuerpo"])
            nota = str(slide["visual_nota"])
            ctx[f"slide_{idx}_encabezado"] = enc
            ctx[f"slide_{idx}_cuerpo"] = cuerpo
            ctx[f"slide_{idx}_nota"] = nota
            slide_lines.append(f"{idx}. **Slide {idx} — {enc}:** {cuerpo} *(Visual: {nota})*")
        ctx["carousel_slides_markdown"] = "\n".join(slide_lines)

        # Stories
        sto = topic.get("stories") or {}
        if not isinstance(sto, Mapping):
            raise TemplateRenderError(f"Sección 'stories' inválida en tema '{topic.get('id', '?')}'")
        ctx["story_tema_dia"] = str(sto.get("tema_dia", ""))
        for idx, frm in enumerate(sto.get("frames", []), start=1):
            ctx[f"frame_{idx}_tipo"] = str(frm["tipo"])
            ctx[f"frame_{idx}_texto"] = str(frm["texto_pantalla"])
            ctx[f"frame_{idx}_sticker"] = str(frm["sticker"])

        # Facebook
        fb = topic.get("facebook") or {}
        if not isinstance(fb, Mapping):
            raise TemplateRenderError(f"Sección 'facebook' inválida en tema '{topic.get('id', '?')}'")
        ctx["fb_gancho_comunidad"] = str(fb.get("gancho_comunidad", ""))
        ctx["fb_pregunta_debate"] = str(fb.get("pregunta_debate", ""))
        ctx["fb_evento_titulo"] = str(fb.get("evento_titulo", ""))
        ctx["fb_evento_horario"] = str(fb.get("evento_horario", ""))
        ctx["fb_evento_cupos"] = str(fb.get("evento_cupos", ""))
    except KeyError as exc:
        raise TemplateRenderError(
            f"Falta clave requerida {exc!s} en tema '{topic.get('id', '?')}'"
        ) from exc
    except (TypeError, AttributeError) as exc:
        raise TemplateRenderError(
            f"Estructura inválida en tema '{topic.get('id', '?')}': {exc}"
        ) from exc

    return ctx


def _extract_caption(rendered_md: str) -> str:
    match = CAPTION_BLOCK_RE.search(rendered_md)
    if match:
        return match.group(1).strip()
    return rendered_md.strip()


def _is_valid_https_url(url: str) -> bool:
    if not url.startswith("https://"):
        return False
    parsed = urllib.parse.urlsplit(url)
    return bool(parsed.netloc)


def _is_valid_jpeg_https_url(url: str) -> bool:
    if not _is_valid_https_url(url):
        return False
    parsed = urllib.parse.urlsplit(url)
    path_lower = parsed.path.lower()
    return path_lower.endswith(".jpg") or path_lower.endswith(".jpeg")


def _is_valid_video_https_url(url: str) -> bool:
    if not _is_valid_https_url(url):
        return False
    parsed = urllib.parse.urlsplit(url)
    path_lower = parsed.path.lower()
    return path_lower.endswith(".mp4") or path_lower.endswith(".mov")


def validate_platform_constraints(deliverable: Deliverable, now_ts: int | None = None) -> None:
    """Valida estrictamente restricciones de WordPress REST API y Meta Graph API."""
    now_sec = int(time.time()) if now_ts is None else int(now_ts)
    payload = deliverable.api_payload

    if deliverable.channel == "wp":
        if deliverable.utm_url and not _is_valid_https_url(deliverable.utm_url):
            raise PlatformConstraintError(f"WordPress utm_url debe usar HTTPS: '{deliverable.utm_url}'")
        base_url = str(payload.get("wp_base_url") or "")
        if base_url and not _is_valid_https_url(base_url):
            raise PlatformConstraintError(f"WordPress base_url debe usar HTTPS: '{base_url}'")

        status = str(payload.get("status") or "")
        if status not in {"draft", "future", "publish", "pending", "private"}:
            raise PlatformConstraintError(f"Estado WordPress inválido: '{status}'")

        for tax_key in ("categories", "tags"):
            tax_val = payload.get(tax_key)
            if tax_val is not None:
                if not isinstance(tax_val, list) or any(
                    isinstance(x, bool) or not isinstance(x, int) for x in tax_val
                ):
                    raise PlatformConstraintError(
                        f"WordPress '{tax_key}' debe ser list[int], recibido: {tax_val!r}"
                    )

        if status == "future":
            date_gmt = payload.get("date_gmt")
            if not isinstance(date_gmt, str) or not date_gmt.strip():
                raise PlatformConstraintError("WordPress status='future' requiere date_gmt ISO-8601")
            try:
                dt_future = datetime.fromisoformat(date_gmt.replace("Z", "+00:00"))
            except ValueError as exc:
                raise PlatformConstraintError(f"WordPress date_gmt inválido: '{date_gmt}'") from exc
            if dt_future.tzinfo is None:
                dt_future = dt_future.replace(tzinfo=timezone.utc)
            if dt_future.timestamp() <= now_sec:
                raise PlatformConstraintError("WordPress status='future' requiere date_gmt en el futuro")
        return

    if deliverable.channel == "ig":
        media_type = str(payload.get("media_type") or "")
        if media_type not in {"IMAGE", "CAROUSEL", "REELS", "STORIES"}:
            raise PlatformConstraintError(f"Instagram media_type inválido: '{media_type}'")

        if "scheduled_publish_time" in payload or "published" in payload:
            raise PlatformConstraintError(
                "Instagram Graph API no soporta 'scheduled_publish_time' ni 'published' nativos"
            )

        if media_type == "STORIES" and "caption" in payload:
            raise PlatformConstraintError("Instagram STORIES no acepta parámetro 'caption' en la API")

        caption = payload.get("caption")
        if caption is not None:
            cap_str = str(caption)
            if len(cap_str) > 2200:
                raise PlatformConstraintError(
                    f"Caption de Instagram excede 2,200 caracteres ({len(cap_str)})"
                )
            hashtags = HASHTAG_RE.findall(cap_str)
            if len(hashtags) > 30:
                raise PlatformConstraintError(
                    f"Caption de Instagram excede 30 hashtags ({len(hashtags)})"
                )
            mentions = MENTION_RE.findall(cap_str)
            if len(mentions) > 20:
                raise PlatformConstraintError(
                    f"Caption de Instagram excede 20 @menciones ({len(mentions)})"
                )

        if media_type == "CAROUSEL":
            children = payload.get("children")
            if not isinstance(children, list) or not (2 <= len(children) <= 10):
                count = len(children) if isinstance(children, list) else 0
                raise PlatformConstraintError(
                    f"Instagram CAROUSEL requiere entre 2 y 10 ítems en children (recibido: {count})"
                )
            for idx, child in enumerate(children, start=1):
                if not isinstance(child, dict):
                    raise PlatformConstraintError(f"Ítem {idx} de CAROUSEL debe ser dict")
                img_url = str(child.get("image_url") or "")
                if not _is_valid_jpeg_https_url(img_url):
                    raise PlatformConstraintError(
                        f"Ítem {idx} de CAROUSEL requiere image_url HTTPS .jpg/.jpeg: '{img_url}'"
                    )
                if "alt_text" in child and len(str(child["alt_text"])) > 1000:
                    raise PlatformConstraintError(f"alt_text en ítem {idx} de CAROUSEL excede 1000 caracteres")

        elif media_type == "IMAGE":
            img_url = str(payload.get("image_url") or "")
            if not _is_valid_jpeg_https_url(img_url):
                raise PlatformConstraintError(f"Instagram IMAGE requiere image_url HTTPS .jpg/.jpeg: '{img_url}'")
            if "alt_text" in payload and len(str(payload["alt_text"])) > 1000:
                raise PlatformConstraintError("alt_text de Instagram IMAGE excede 1000 caracteres")

        elif media_type == "REELS":
            if "alt_text" in payload:
                raise PlatformConstraintError("Instagram REELS no soporta parámetro 'alt_text'")
            vid_url = str(payload.get("video_url") or "")
            if not _is_valid_video_https_url(vid_url):
                raise PlatformConstraintError(f"Instagram REELS requiere video_url HTTPS .mp4/.mov: '{vid_url}'")
            cover_url = payload.get("cover_url")
            if cover_url is not None and not _is_valid_jpeg_https_url(str(cover_url)):
                raise PlatformConstraintError(f"Instagram REELS cover_url debe ser HTTPS .jpg/.jpeg: '{cover_url}'")

        elif media_type == "STORIES":
            if "alt_text" in payload:
                raise PlatformConstraintError("Instagram STORIES no soporta parámetro 'alt_text'")
            img_url = payload.get("image_url")
            vid_url = payload.get("video_url")
            if img_url is not None:
                if not _is_valid_jpeg_https_url(str(img_url)):
                    raise PlatformConstraintError(f"Instagram STORIES image_url debe ser HTTPS .jpg/.jpeg: '{img_url}'")
            elif vid_url is not None:
                if not _is_valid_video_https_url(str(vid_url)):
                    raise PlatformConstraintError(f"Instagram STORIES video_url debe ser HTTPS .mp4/.mov: '{vid_url}'")
            else:
                raise PlatformConstraintError("Instagram STORIES requiere image_url o video_url HTTPS")
        return

    if deliverable.channel == "fb":
        endpoint = str(payload.get("endpoint") or "feed")
        if endpoint not in {"feed", "photos", "videos"}:
            raise PlatformConstraintError(f"Endpoint de Facebook inválido: '{endpoint}'")
        for url_key in ("link", "url", "file_url"):
            u_val = payload.get(url_key)
            if u_val is not None and not _is_valid_https_url(str(u_val)):
                raise PlatformConstraintError(f"Facebook '{url_key}' debe usar HTTPS: '{u_val}'")
        if "scheduled_publish_time" in payload:
            sched = payload["scheduled_publish_time"]
            if isinstance(sched, bool) or not isinstance(sched, int):
                raise PlatformConstraintError(
                    f"Facebook scheduled_publish_time debe ser entero UNIX en segundos: {sched!r}"
                )
            if sched >= 10_000_000_000:
                raise PlatformConstraintError(
                    f"Facebook scheduled_publish_time parece estar en milisegundos, se requieren segundos UNIX: {sched}"
                )
            if payload.get("published") is not False:
                raise PlatformConstraintError(
                    "Facebook scheduled_publish_time requiere 'published': False"
                )
            min_ts = now_sec + 600
            max_ts = now_sec + 30 * 86400
            if not (min_ts <= sched <= max_ts):
                raise PlatformConstraintError(
                    f"Facebook scheduled_publish_time ({sched}) fuera de ventana válida [now+600 .. now+30d]"
                )
        return


def generate_deliverable(
    task: ScheduledTask,
    topic: Mapping[str, Any],
    config: AppConfig,
    templates_dir: Path,
    *,
    now_ts: int | None = None,
) -> Deliverable:
    """Genera un Deliverable renderizado y validado contra las reglas de la plataforma."""
    tpl_path = Path(templates_dir) / task.template_name
    if not tpl_path.exists():
        raise TemplateRenderError(f"Plantilla no encontrada: '{tpl_path}'")

    try:
        raw_tpl = tpl_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise TemplateRenderError(f"No se pudo leer la plantilla '{tpl_path}': {exc}") from exc
    ctx = build_template_context(
        topic,
        config,
        run_date=task.run_date,
        channel=task.channel,
        slot=task.slot,
        idempotency_key=task.idempotency_key,
    )
    for id_label, id_val in (
        ("topic_slug", ctx["topic_slug"]),
        ("channel", task.channel),
        ("slot", task.slot),
    ):
        if not is_safe_identifier(id_val):
            raise TemplateRenderError(f"Identificador '{id_label}' inseguro o inválido: {id_val!r}")
    rendered_md = render_template_text(raw_tpl, ctx, escape_html=False)

    html_body: str | None = None
    svg_infographic: str | None = None
    api_payload: dict[str, Any] = {}
    utm_url = ""

    if task.channel == "wp":
        html_body = markdown_to_basic_html(rendered_md)
        svg_path = Path(templates_dir) / "wordpress" / "infografia_base.svg"
        if svg_path.exists():
            svg_raw = svg_path.read_text(encoding="utf-8-sig")
            svg_infographic = render_template_text(svg_raw, ctx, escape_html=True)

        cat_id = int(config.channels.wp_category_ids.get(str(topic["cluster"]), 1))
        wp_status = config.env.get(config.channels.wp_default_status_env) or config.channels.wp_default_status
        if wp_status not in config.channels.wp_allowed_statuses:
            wp_status = "draft"
        utm_url = ctx["utm_wp_url"]
        api_payload = {
            "wp_base_url": config.channels.wp_base_url,
            "title": ctx["topic_titulo"],
            "slug": ctx["topic_slug"],
            "status": wp_status,
            "excerpt": ctx["topic_resumen"],
            "content": html_body,
            "categories": [cat_id],
            "tags": [],
            "meta": {
                "description": ctx["topic_meta_description"],
                "focus_keyword": ctx["topic_keyword_principal"],
                "cluster": ctx["topic_cluster"],
                "utm_cta_url": utm_url,
            },
            "media_filename": ctx["infografia_archivo_svg"],
        }
        if wp_status == "future":
            try:
                tz = ZoneInfo(config.cadence.timezone)
            except ZoneInfoNotFoundError:
                tz = timezone.utc
            hour_parts = config.cadence.wp_publish_hour_local.split(":")
            hh = int(hour_parts[0]) if len(hour_parts) >= 1 and hour_parts[0].isdigit() else 7
            mm = int(hour_parts[1]) if len(hour_parts) >= 2 and hour_parts[1].isdigit() else 30
            run_dt = date.fromisoformat(task.run_date)
            local_dt = datetime(run_dt.year, run_dt.month, run_dt.day, hh, mm, tzinfo=tz)
            api_payload["date_gmt"] = local_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    elif task.channel == "ig":
        utm_url = ctx["utm_ig_url"]
        raw_photos = config.studio.raw.get("studio_photos_https")
        use_live_photos = (config.env.get("USE_STUDIO_PHOTOS_FOR_IG") or "").strip().lower() == "true"
        live_photos = (
            [
                str(u).strip()
                for u in (raw_photos if isinstance(raw_photos, list) else [])
                if isinstance(u, str) and _is_valid_jpeg_https_url(u.strip())
            ]
            if use_live_photos
            else []
        )
        topic_seed = sum(ord(ch) for ch in str(ctx["topic_slug"]))
        primary_photo = live_photos[topic_seed % len(live_photos)] if live_photos else ctx["infografia_imagen_url"]

        if task.template_name.endswith("reel_script.md"):
            caption = _extract_caption(rendered_md)
            cover_url = primary_photo if live_photos else ctx["video_cover_url"]
            api_payload = {
                "media_type": "REELS",
                "video_url": ctx["video_reel_url"],
                "cover_url": cover_url,
                "caption": caption,
                "share_to_feed": True,
            }
        elif task.template_name.endswith("carousel_slides.md"):
            caption = _extract_caption(rendered_md)
            slides_list = (topic.get("carousel") or {}).get("slides", [])
            yyyy, mm, _ = task.run_date.split("-")
            children = []
            for idx, slide in enumerate(slides_list, start=1):
                if live_photos:
                    slide_img = live_photos[(topic_seed + idx - 1) % len(live_photos)]
                else:
                    slide_img = (
                        f"{config.channels.wp_public_media_base_url}/{yyyy}/{mm}/{ctx['topic_slug']}-slide-{idx:02d}.jpg"
                    )
                slide_alt = f"{slide['encabezado']}: {slide['cuerpo']}"[:950]
                children.append(
                    {
                        "is_carousel_item": True,
                        "image_url": slide_img,
                        "alt_text": slide_alt,
                    }
                )
            api_payload = {
                "media_type": "CAROUSEL",
                "children": children,
                "caption": caption,
            }
        elif task.template_name.endswith("stories_diarias.md"):
            api_payload = {
                "media_type": "STORIES",
                "image_url": primary_photo,
            }
        else:
            caption = _extract_caption(rendered_md)
            api_payload = {
                "media_type": "IMAGE",
                "image_url": primary_photo,
                "alt_text": ctx["infografia_alt_text"][:950],
                "caption": caption,
            }

    elif task.channel == "fb":
        if task.template_name.endswith("evento_rodada.md"):
            utm_url = ctx["utm_fb_evento_url"]
        elif task.template_name.endswith("post_comunidad_local.md"):
            fb_source = config.studio.utm_defaults.get("fb_source", "facebook")
            utm_medium = config.studio.utm_defaults.get("utm_medium", "organic")
            utm_url = build_utm_url(config.studio.url_reservas, None, fb_source, utm_medium, ctx["topic_slug"])
        else:
            utm_url = ctx["utm_fb_url"]

        fb_message = (
            f"{ctx['topic_titulo']}\n\n"
            f"{ctx['fb_gancho_comunidad']}\n\n"
            f"{ctx['topic_cta_local']}\n"
            f"Horarios: {ctx['studio_horarios_resumen']}\n"
            f"Reserva o conoce más: {utm_url}"
        )
        api_payload = {
            "endpoint": "feed",
            "message": fb_message,
            "link": utm_url,
            "published": True,
        }

    deliverable = Deliverable(
        task=task,
        channel=task.channel,
        slot=task.slot,
        title=ctx["topic_titulo"],
        slug=ctx["topic_slug"],
        preview_markdown=rendered_md,
        html_body=html_body,
        svg_infographic=svg_infographic,
        api_payload=api_payload,
        utm_url=utm_url,
    )
    validate_platform_constraints(deliverable, now_ts=now_ts)
    canonical = json.dumps(
        {
            "key": task.idempotency_key,
            "title": deliverable.title,
            "slug": deliverable.slug,
            "preview": deliverable.preview_markdown,
            "api_payload": deliverable.api_payload,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    deliverable.content_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return deliverable


__all__ = [
    "Deliverable",
    "PlatformConstraintError",
    "TemplateRenderError",
    "build_template_context",
    "build_utm_url",
    "generate_deliverable",
    "load_backlog",
    "markdown_to_basic_html",
    "render_template_text",
    "validate_platform_constraints",
]
