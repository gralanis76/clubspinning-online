"""Generador de sitio estático HTML SEO-first para Cloudflare Pages (stdlib-only).

Construye el blog estático en ``site/blog/`` integrado con la landing principal
de ``clubspinning.online``, generando artículos HTML ultraligeros (< 25 KB),
índice filtrable, infografías SVG inline, JSON-LD (ExerciseGym + BlogPosting +
FAQPage + BreadcrumbList), Open Graph, sitemap.xml, robots.txt y _headers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import html
import json
from pathlib import Path
import re
from typing import Any, Mapping, Sequence
import urllib.parse
import xml.etree.ElementTree as ET

from automation import AutomationError
from automation.cadence_engine import atomic_write_text
from automation.config_loader import AppConfig, is_safe_identifier
from automation.content_generator import Deliverable, build_utm_url


class SiteBuildError(AutomationError, ValueError):
    """Error durante la generación del sitio estático HTML."""


MANIFEST_FILENAME = "posts_manifest.json"
DEFAULT_OG_IMAGE_PATH = "/ClubSpinning_Foto1.jpg"


@dataclass(frozen=True)
class StaticPostMeta:
    topic_id: str
    slug: str
    title: str
    meta_description: str
    cluster: str
    cluster_nombre: str
    published_date: str
    modified_date: str
    template_type: str
    reading_minutes: int
    url_path: str
    canonical_url: str
    og_image_url: str
    svg_asset_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "slug": self.slug,
            "title": self.title,
            "meta_description": self.meta_description,
            "cluster": self.cluster,
            "cluster_nombre": self.cluster_nombre,
            "published_date": self.published_date,
            "modified_date": self.modified_date,
            "template_type": self.template_type,
            "reading_minutes": self.reading_minutes,
            "url_path": self.url_path,
            "canonical_url": self.canonical_url,
            "og_image_url": self.og_image_url,
            "svg_asset_path": self.svg_asset_path,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> StaticPostMeta:
        return cls(
            topic_id=str(data["topic_id"]),
            slug=str(data["slug"]),
            title=str(data["title"]),
            meta_description=str(data.get("meta_description") or ""),
            cluster=str(data.get("cluster") or "general"),
            cluster_nombre=str(data.get("cluster_nombre") or "Spinning"),
            published_date=str(data.get("published_date") or ""),
            modified_date=str(data.get("modified_date") or data.get("published_date") or ""),
            template_type=str(data.get("template_type") or "articulo_educativo"),
            reading_minutes=int(data.get("reading_minutes") or 4),
            url_path=str(data["url_path"]),
            canonical_url=str(data["canonical_url"]),
            og_image_url=str(data.get("og_image_url") or ""),
            svg_asset_path=str(data["svg_asset_path"]) if data.get("svg_asset_path") else None,
        )


@dataclass(frozen=True)
class SiteBuildResult:
    site_dir: Path
    article_paths: list[Path]
    blog_index_path: Path
    sitemap_path: Path
    robots_path: Path
    headers_path: Path
    manifest_path: Path
    total_posts: int


def _esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def _safe_json_ld(data: Any) -> str:
    """Serializa JSON-LD escapando secuencias '</' para prevenir cierre prematuro de <script>."""
    return json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/")


def _estimate_reading_minutes(topic: Mapping[str, Any]) -> int:
    chunks: list[str] = [
        str(topic.get("titulo") or ""),
        str(topic.get("resumen_ejecutivo") or ""),
        str(topic.get("introduccion") or ""),
    ]
    for sec in topic.get("secciones") or []:
        if isinstance(sec, Mapping):
            chunks.append(str(sec.get("subtitulo") or ""))
            chunks.append(str(sec.get("contenido") or ""))
            chunks.append(str(sec.get("punto_accion") or ""))
    for fq in topic.get("faq") or []:
        if isinstance(fq, Mapping):
            chunks.append(str(fq.get("pregunta") or ""))
            chunks.append(str(fq.get("respuesta") or ""))
    words = len(re.findall(r"\w+", " ".join(chunks)))
    return max(2, min(12, round(words / 180) + 1))


def _resolve_site_base_url(config: AppConfig) -> str:
    cf = config.channels.raw.get("cloudflare_pages")
    if isinstance(cf, Mapping) and isinstance(cf.get("site_url"), str) and cf["site_url"].startswith("https://"):
        return cf["site_url"].rstrip("/")
    return config.studio.sitio_web.rstrip("/")


def _resolve_default_og_image(config: AppConfig) -> str:
    base = _resolve_site_base_url(config)
    cf = config.channels.raw.get("cloudflare_pages")
    if isinstance(cf, Mapping):
        og = cf.get("default_og_image_url")
        if isinstance(og, str) and og.startswith("https://"):
            return og
    return f"{base}{DEFAULT_OG_IMAGE_PATH}"


def _build_whatsapp_trial_url(config: AppConfig, topic_slug: str, keyword: str = "PRUEBA") -> str:
    base = config.studio.whatsapp_url_base.rstrip("/")
    msg = (
        f"¡Hola! Leí el artículo '{topic_slug}' en el blog de {config.studio.marca_corta} "
        f"y quiero agendar mi 1ra Clase Muestra GRATIS ({keyword})."
    )
    return f"{base}?text={urllib.parse.quote(msg)}"


def _resolve_geo(config: AppConfig) -> tuple[float, float] | None:
    geo = config.studio.raw.get("geo")
    if isinstance(geo, Mapping):
        lat = geo.get("latitude")
        lon = geo.get("longitude")
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
            return float(lat), float(lon)
    return None


def _build_studio_json_ld(config: AppConfig, base_url: str, og_image_url: str) -> dict[str, Any]:
    studio = config.studio
    postal_code = str(studio.raw.get("codigo_postal") or "")
    region = str(studio.raw.get("estado") or studio.ciudad)
    street = studio.direccion
    node: dict[str, Any] = {
        "@type": "ExerciseGym",
        "@id": f"{base_url}/#studio",
        "name": studio.nombre,
        "url": f"{base_url}/",
        "image": og_image_url,
        "telephone": studio.whatsapp_e164,
        "priceRange": "$$",
        "address": {
            "@type": "PostalAddress",
            "streetAddress": street,
            "addressLocality": studio.ciudad,
            "addressRegion": region,
            "addressCountry": "MX",
        },
        "openingHoursSpecification": [
            {
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                "opens": "06:00",
                "closes": "09:40",
            },
            {
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                "opens": "18:00",
                "closes": "20:40",
            },
        ],
    }
    if postal_code:
        node["address"]["postalCode"] = postal_code
    geo = _resolve_geo(config)
    if geo is not None:
        node["geo"] = {
            "@type": "GeoCoordinates",
            "latitude": geo[0],
            "longitude": geo[1],
        }
    ig_handle = studio.instagram_handle.lstrip("@")
    same_as: list[str] = []
    if ig_handle:
        same_as.append(f"https://www.instagram.com/{ig_handle}/")
    if studio.facebook_page_name:
        same_as.append(f"https://www.facebook.com/{ig_handle or 'clubspinning.online'}/")
    if same_as:
        node["sameAs"] = same_as
    return node


def _shared_css() -> str:
    """Estilos inline compactos alineados 1:1 con la estética de clubspinning.online."""
    return """
  :root {
    --bg: #07090e;
    --bg-alt: #0d111a;
    --surface: #131926;
    --surface-hover: #1b2336;
    --border: rgba(255, 255, 255, 0.1);
    --border-highlight: rgba(37, 211, 102, 0.45);
    --text: #f8fafc;
    --text-dim: #94a3b8;
    --whatsapp: #25d366;
    --whatsapp-dark: #1da851;
    --neon: #a3e635;
    --amber: #fbbf24;
    --cyan: #38bdf8;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html { background: var(--bg); color: var(--text); scroll-behavior: smooth; }
  body {
    background: radial-gradient(circle at 50% 0%, #162238 0%, var(--bg) 55%);
    color: var(--text);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    line-height: 1.65;
    min-height: 100vh;
    padding-bottom: 92px;
  }
  a { color: var(--neon); text-decoration: none; }
  a:hover { text-decoration: underline; }
  .top-promo {
    background: linear-gradient(90deg, #059669, #10b981, #059669);
    color: #04130b;
    text-align: center;
    padding: 9px 16px;
    font-size: 0.84rem;
    font-weight: 800;
    letter-spacing: 0.02em;
    text-transform: uppercase;
  }
  .navbar {
    position: sticky;
    top: 0;
    z-index: 100;
    background: rgba(7, 9, 14, 0.88);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border-bottom: 1px solid var(--border);
  }
  .nav-inner {
    max-width: 1120px;
    margin: 0 auto;
    padding: 12px 20px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
  }
  .brand {
    font-family: 'Oswald', sans-serif;
    font-size: 1.25rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--text);
    text-decoration: none;
  }
  .brand span { color: var(--neon); }
  .nav-links { display: flex; gap: 18px; align-items: center; flex-wrap: wrap; }
  .nav-links a { color: var(--text-dim); font-size: 0.9rem; font-weight: 600; }
  .nav-links a:hover, .nav-links a.active { color: var(--text); text-decoration: none; }
  .btn-wa {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    background: linear-gradient(135deg, var(--whatsapp), var(--whatsapp-dark));
    color: #03150b;
    font-weight: 800;
    padding: 12px 22px;
    border-radius: 999px;
    text-decoration: none;
    box-shadow: 0 8px 24px rgba(37, 211, 102, 0.28);
    transition: transform 0.15s ease, box-shadow 0.15s ease;
  }
  .btn-wa:hover { transform: translateY(-1px); text-decoration: none; box-shadow: 0 12px 28px rgba(37, 211, 102, 0.4); }
  .btn-nav { padding: 8px 16px; font-size: 0.85rem; }
  .btn-secondary {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--text);
    font-weight: 600;
    padding: 11px 18px;
    border-radius: 999px;
    text-decoration: none;
  }
  .btn-secondary:hover { background: var(--surface-hover); text-decoration: none; }
  .wrap { max-width: 860px; margin: 0 auto; padding: 32px 20px 48px; }
  .wrap-wide { max-width: 1120px; margin: 0 auto; padding: 36px 20px 56px; }
  .breadcrumb { font-size: 0.85rem; color: var(--text-dim); margin-bottom: 18px; display: flex; gap: 8px; flex-wrap: wrap; }
  .breadcrumb a { color: var(--text-dim); }
  .badge {
    display: inline-block;
    background: rgba(163, 230, 53, 0.12);
    color: var(--neon);
    border: 1px solid rgba(163, 230, 53, 0.35);
    padding: 4px 12px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  h1, h2, h3 { font-family: 'Oswald', sans-serif; line-height: 1.2; letter-spacing: 0.01em; }
  h1 { font-size: clamp(1.9rem, 4vw, 2.8rem); margin: 14px 0 14px; }
  h2 { font-size: clamp(1.35rem, 2.6vw, 1.75rem); margin: 34px 0 12px; color: var(--text); }
  h3 { font-size: 1.15rem; margin: 20px 0 8px; color: var(--neon); }
  p { margin-bottom: 16px; color: #dbe5f3; }
  .meta-row { display: flex; gap: 16px; flex-wrap: wrap; font-size: 0.88rem; color: var(--text-dim); margin-bottom: 24px; }
  .summary-box {
    background: var(--surface);
    border: 1px solid var(--border-highlight);
    border-left: 4px solid var(--neon);
    border-radius: 14px;
    padding: 20px 22px;
    margin: 22px 0 28px;
  }
  .summary-box strong { color: var(--neon); display: block; margin-bottom: 8px; text-transform: uppercase; font-size: 0.85rem; letter-spacing: 0.04em; }
  .action-tip {
    background: rgba(56, 189, 248, 0.08);
    border: 1px solid rgba(56, 189, 248, 0.28);
    border-radius: 12px;
    padding: 14px 16px;
    margin: 12px 0 22px;
    font-size: 0.95rem;
  }
  .action-tip strong { color: var(--cyan); }
  .svg-frame {
    background: var(--bg-alt);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 14px;
    margin: 26px 0;
    overflow: hidden;
  }
  .svg-frame svg { width: 100%; height: auto; display: block; border-radius: 10px; }
  .video-frame {
    position: relative;
    padding-bottom: 56.25%;
    height: 0;
    overflow: hidden;
    border-radius: 16px;
    border: 1px solid var(--border);
    margin: 26px 0;
    background: #000;
  }
  .video-frame iframe { position: absolute; inset: 0; width: 100%; height: 100%; border: 0; }
  .cta-card {
    background: linear-gradient(145deg, #13221c, #131926);
    border: 1px solid var(--border-highlight);
    border-radius: 18px;
    padding: 26px 24px;
    margin: 34px 0;
  }
  .cta-card h2 { margin-top: 0; color: var(--text); }
  .cta-actions { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 16px; }
  .faq-list { display: grid; gap: 12px; margin: 16px 0 28px; }
  details {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px 18px;
  }
  summary { cursor: pointer; font-weight: 700; color: var(--text); }
  details p { margin: 10px 0 0; color: var(--text-dim); }
  .filter-bar { display: flex; gap: 10px; flex-wrap: wrap; margin: 22px 0 28px; }
  .filter-btn {
    background: var(--surface);
    color: var(--text-dim);
    border: 1px solid var(--border);
    padding: 8px 16px;
    border-radius: 999px;
    font-weight: 600;
    font-size: 0.86rem;
    cursor: pointer;
  }
  .filter-btn.active, .filter-btn:hover { background: rgba(163, 230, 53, 0.14); color: var(--neon); border-color: rgba(163, 230, 53, 0.45); }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 20px; }
  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 22px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    transition: transform 0.15s ease, border-color 0.15s ease;
  }
  .card:hover { transform: translateY(-2px); border-color: var(--border-highlight); }
  .card h2 { font-size: 1.25rem; margin: 4px 0; }
  .card h2 a { color: var(--text); }
  .card p { font-size: 0.93rem; color: var(--text-dim); margin: 0; flex: 1; }
  .card-meta { font-size: 0.8rem; color: var(--text-dim); display: flex; justify-content: space-between; margin-top: 8px; }
  footer {
    border-top: 1px solid var(--border);
    text-align: center;
    padding: 28px 20px;
    color: var(--text-dim);
    font-size: 0.88rem;
  }
  footer a { color: var(--text-dim); }
  .sticky-mobile-cta {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    background: rgba(7, 9, 14, 0.94);
    backdrop-filter: blur(12px);
    border-top: 1px solid var(--border);
    padding: 12px 16px;
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 12px;
    z-index: 95;
  }
  @media (min-width: 769px) { .sticky-mobile-cta { display: none; } body { padding-bottom: 24px; } }
""".strip()


def _sanitize_embed_url(url: str) -> str | None:
    if not url or not url.startswith("https://"):
        return None
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if host in {"www.youtube.com", "youtube.com", "www.youtube-nocookie.com", "youtube-nocookie.com"}:
        path = parts.path
        return urllib.parse.urlunsplit(("https", "www.youtube-nocookie.com", path, parts.query, ""))
    return None


def _render_gtag_snippet(config: AppConfig) -> str:
    gtag_id = str(config.studio.raw.get("google_tag_id") or "").strip()
    if not gtag_id or not re.match(r"^(?:AW|G|GT)-[A-Za-z0-9-]+$", gtag_id):
        return ""
    safe_id = _esc(gtag_id)
    return (
        f'<script async src="https://www.googletagmanager.com/gtag/js?id={safe_id}"></script>\n'
        "<script>\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        "  function gtag(){dataLayer.push(arguments);}\n"
        "  gtag('js', new Date());\n"
        f"  gtag('config', '{safe_id}');\n"
        "</script>"
    )


def render_article_html(
    deliverable: Deliverable,
    topic: Mapping[str, Any],
    config: AppConfig,
    run_date: str,
    related_posts: Sequence[StaticPostMeta] = (),
) -> tuple[str, StaticPostMeta]:
    """Renderiza un artículo completo HTML5 SEO-first con JSON-LD, Open Graph y CTA presencial."""
    slug = str(topic["slug"]).strip()
    if not is_safe_identifier(slug):
        raise SiteBuildError(f"Slug inválido para artículo estático: {slug!r}")

    base_url = _resolve_site_base_url(config)
    studio = config.studio
    url_path = f"/blog/{slug}/"
    canonical_url = f"{base_url}{url_path}"
    og_image_url = _resolve_default_og_image(config)
    title = str(topic.get("titulo") or deliverable.title).strip()
    meta_desc = str(topic.get("meta_description") or topic.get("resumen_ejecutivo") or "").strip()
    cluster = str(topic.get("cluster") or "general")
    cluster_nombre = str(topic.get("cluster_nombre") or cluster.replace("_", " ").title())
    template_type = str(topic.get("wp_template_type") or "articulo_educativo")
    reading_minutes = _estimate_reading_minutes(topic)
    dm_keyword = str(topic.get("dm_keyword") or "PRUEBA")
    wa_cta_url = _build_whatsapp_trial_url(config, slug, dm_keyword)
    landing_utm_url = build_utm_url(
        base_url,
        None,
        source="blog",
        medium="organic",
        campaign=slug,
        content="cta_articulo",
    )
    maps_url = str(studio.raw.get("google_maps_url") or f"{base_url}/#ubicacion")
    if not maps_url.startswith("https://"):
        maps_url = f"{base_url}/#ubicacion"

    # Construir cuerpo de secciones
    sections_html_parts: list[str] = []
    secciones = topic.get("secciones") or []
    mid_idx = max(1, len(secciones) // 2)
    for idx, sec in enumerate(secciones, start=1):
        if not isinstance(sec, Mapping):
            continue
        sub = _esc(sec.get("subtitulo") or f"Paso {idx}")
        body = _esc(sec.get("contenido") or "")
        tip = str(sec.get("punto_accion") or "").strip()
        block = f"<section>\n  <h2>{sub}</h2>\n  <p>{body}</p>"
        if tip:
            block += f'\n  <div class="action-tip"><strong>Tip en sala:</strong> {_esc(tip)}</div>'
        block += "\n</section>"
        sections_html_parts.append(block)
        if idx == mid_idx:
            sections_html_parts.append(
                '<aside class="cta-card" aria-label="Invitación a clase muestra">\n'
                f'  <p style="margin-bottom:10px; font-weight:700; color:#a3e635;">¿Quieres vivirlo en persona en {_esc(studio.colonia)}?</p>\n'
                f'  <p style="margin-bottom:14px;">{_esc(studio.oferta_primera_clase)}. Solo {_esc(studio.capacidad_bicis)} bicis por clase ({_esc(studio.duracion_clase_min)} min) para cuidarte desde el minuto 1.</p>\n'
                f'  <a class="btn-wa" href="{_esc(wa_cta_url)}" target="_blank" rel="noopener">Apartar mi 1ra Clase Gratis por WhatsApp</a>\n'
                "</aside>"
            )

    # Infografía SVG inline si aplica
    svg_block = ""
    svg_asset_path: str | None = None
    if deliverable.svg_infographic:
        svg_asset_path = f"/blog/assets/{slug}.svg"
        info_meta = topic.get("infografia") if isinstance(topic.get("infografia"), Mapping) else {}
        info_title = _esc(info_meta.get("titulo") or f"Infografía: {title}")
        svg_block = (
            '<section aria-label="Infografía visual">\n'
            f"  <h2>{info_title}</h2>\n"
            f'  <div class="svg-frame">{deliverable.svg_infographic}</div>\n'
            "</section>"
        )

    # Video embed externo (cero .mp4 local)
    video_block = ""
    video_meta = topic.get("video") if isinstance(topic.get("video"), Mapping) else None
    if template_type == "post_video" and video_meta:
        embed_url = _sanitize_embed_url(str(video_meta.get("youtube_embed_url") or ""))
        video_title = _esc(video_meta.get("titulo") or title)
        if embed_url:
            video_block = (
                '<section aria-label="Video guía">\n'
                f"  <h2>Video: {video_title}</h2>\n"
                '  <div class="video-frame">\n'
                f'    <iframe src="{_esc(embed_url)}" title="{video_title}" loading="lazy" '
                'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" '
                "allowfullscreen></iframe>\n"
                "  </div>\n"
                "</section>"
            )

    # Bloque FAQ (<details>) + entidades JSON-LD FAQPage
    faq_items = [fq for fq in (topic.get("faq") or []) if isinstance(fq, Mapping) and fq.get("pregunta")]
    faq_html = ""
    faq_ld_entities: list[dict[str, Any]] = []
    if faq_items:
        det_parts: list[str] = []
        for fq in faq_items:
            q_text = str(fq["pregunta"]).strip()
            a_text = str(fq.get("respuesta") or "").strip()
            det_parts.append(f"<details>\n  <summary>{_esc(q_text)}</summary>\n  <p>{_esc(a_text)}</p>\n</details>")
            faq_ld_entities.append(
                {
                    "@type": "Question",
                    "name": q_text,
                    "acceptedAnswer": {"@type": "Answer", "text": a_text},
                }
            )
        faq_html = (
            '<section aria-label="Preguntas frecuentes">\n'
            "  <h2>Preguntas Frecuentes</h2>\n"
            f'  <div class="faq-list">\n    {"".join(det_parts)}\n  </div>\n'
            "</section>"
        )

    # Artículos relacionados
    related_html = ""
    filtered_rel = [p for p in related_posts if p.slug != slug][:3]
    if filtered_rel:
        cards: list[str] = []
        for rp in filtered_rel:
            cards.append(
                '<article class="card">\n'
                f'  <span class="badge">{_esc(rp.cluster_nombre)}</span>\n'
                f'  <h3><a href="{_esc(rp.url_path)}">{_esc(rp.title)}</a></h3>\n'
                f'  <p>{_esc(rp.meta_description)}</p>\n'
                "</article>"
            )
        related_html = (
            '<section aria-label="Artículos relacionados">\n'
            "  <h2>Sigue leyendo en el Blog</h2>\n"
            f'  <div class="grid">{"".join(cards)}</div>\n'
            "</section>"
        )

    # JSON-LD @graph (ExerciseGym + BlogPosting + FAQPage + BreadcrumbList)
    keywords_list = [str(topic.get("palabra_clave_principal") or "spinning")]
    keywords_list.extend(str(k) for k in (topic.get("palabras_clave_secundarias") or []))
    graph: list[dict[str, Any]] = [
        _build_studio_json_ld(config, base_url, og_image_url),
        {
            "@type": "BlogPosting",
            "@id": f"{canonical_url}#article",
            "headline": title,
            "description": meta_desc,
            "inLanguage": "es-MX",
            "datePublished": run_date,
            "dateModified": run_date,
            "articleSection": cluster_nombre,
            "keywords": ", ".join(k for k in keywords_list if k),
            "image": og_image_url,
            "mainEntityOfPage": {"@type": "WebPage", "@id": canonical_url},
            "author": {"@id": f"{base_url}/#studio"},
            "publisher": {"@id": f"{base_url}/#studio"},
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Inicio", "item": f"{base_url}/"},
                {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{base_url}/blog/"},
                {"@type": "ListItem", "position": 3, "name": title, "item": canonical_url},
            ],
        },
    ]
    if faq_ld_entities:
        graph.append({"@type": "FAQPage", "mainEntity": faq_ld_entities})

    json_ld_str = _safe_json_ld({"@context": "https://schema.org", "@graph": graph})
    gtag_html = _render_gtag_snippet(config)

    article_html = f"""<!DOCTYPE html>
<html lang="es-MX">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)} | {_esc(studio.nombre)}</title>
<meta name="description" content="{_esc(meta_desc)}">
<meta name="theme-color" content="#07090e">
<link rel="canonical" href="{_esc(canonical_url)}">
<meta property="og:type" content="article">
<meta property="og:locale" content="es_MX">
<meta property="og:site_name" content="{_esc(studio.nombre)}">
<meta property="og:title" content="{_esc(title)}">
<meta property="og:description" content="{_esc(meta_desc)}">
<meta property="og:url" content="{_esc(canonical_url)}">
<meta property="og:image" content="{_esc(og_image_url)}">
<meta property="article:published_time" content="{_esc(run_date)}">
<meta property="article:section" content="{_esc(cluster_nombre)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_esc(title)}">
<meta name="twitter:description" content="{_esc(meta_desc)}">
<meta name="twitter:image" content="{_esc(og_image_url)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600;700&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
{gtag_html}
<script type="application/ld+json">
{json_ld_str}
</script>
<style>
{_shared_css()}
</style>
</head>
<body>
<div class="top-promo">Promoción en {_esc(studio.colonia)}: {_esc(studio.oferta_primera_clase)}</div>
<header class="navbar">
  <div class="nav-inner">
    <a class="brand" href="/">Club <span>Spinning</span></a>
    <nav class="nav-links" aria-label="Navegación principal">
      <a href="/">Inicio</a>
      <a href="/#horarios">Horarios</a>
      <a href="/#planes">Membresías</a>
      <a href="/#ubicacion">Ubicación</a>
      <a href="/blog/" class="active">Blog</a>
      <a class="btn-wa btn-nav" href="{_esc(wa_cta_url)}" target="_blank" rel="noopener">Clase Gratis</a>
    </nav>
  </div>
</header>

<main class="wrap">
  <nav class="breadcrumb" aria-label="Ruta de navegación">
    <a href="/">Inicio</a><span>/</span>
    <a href="/blog/">Blog</a><span>/</span>
    <span>{_esc(cluster_nombre)}</span>
  </nav>

  <article>
    <span class="badge">{_esc(cluster_nombre)}</span>
    <h1>{_esc(title)}</h1>
    <div class="meta-row">
      <span>Publicado: <time datetime="{_esc(run_date)}">{_esc(run_date)}</time></span>
      <span>Lectura: ~{reading_minutes} min</span>
      <span>{_esc(studio.nombre)} · {_esc(studio.colonia)}</span>
    </div>

    <div class="summary-box">
      <strong>Lo esencial en 30 segundos</strong>
      <p style="margin:0;">{_esc(topic.get("resumen_ejecutivo") or meta_desc)}</p>
    </div>

    <p>{_esc(topic.get("introduccion") or "")}</p>

    {video_block}
    {svg_block}
    {"".join(sections_html_parts)}
    {faq_html}

    <section class="cta-card" aria-label="Reserva presencial">
      <h2>Ven a probar tu 1ra Clase Muestra GRATIS</h2>
      <p>{_esc(topic.get("cta_estudio_local") or studio.oferta_primera_clase)}</p>
      <p style="font-size:0.92rem; color:#94a3b8;">
        <strong>Ubicación:</strong> {_esc(studio.direccion)}<br>
        <strong>Horarios:</strong> {_esc(studio.horario)}<br>
        <strong>Nota:</strong> {_esc(studio.requisitos_primera_visita)}
      </p>
      <div class="cta-actions">
        <a class="btn-wa" href="{_esc(wa_cta_url)}" target="_blank" rel="noopener">Agendar por WhatsApp ({_esc(dm_keyword)})</a>
        <a class="btn-secondary" href="{_esc(landing_utm_url)}">Ver Horarios y Membresías</a>
        <a class="btn-secondary" href="{_esc(maps_url)}" target="_blank" rel="noopener">Cómo llegar en Maps</a>
      </div>
    </section>
  </article>

  {related_html}
</main>

<footer>
  <p style="margin-bottom:8px; font-weight:600; color:#cbd5e1;">{_esc(studio.nombre)} · {_esc(studio.direccion)}</p>
  <p>
    <a href="/">Inicio</a> &nbsp;·&nbsp;
    <a href="/blog/">Blog</a> &nbsp;·&nbsp;
    <a href="/terminos.html">Términos y condiciones</a> &nbsp;·&nbsp;
    <a href="/privacidad.html">Aviso de privacidad</a>
  </p>
</footer>

<div class="sticky-mobile-cta">
  <a class="btn-wa" style="width:100%; max-width:420px;" href="{_esc(wa_cta_url)}" target="_blank" rel="noopener">
    Agendar 1ra Clase Muestra GRATIS
  </a>
</div>
</body>
</html>
"""
    post_meta = StaticPostMeta(
        topic_id=str(topic["id"]),
        slug=slug,
        title=title,
        meta_description=meta_desc,
        cluster=cluster,
        cluster_nombre=cluster_nombre,
        published_date=run_date,
        modified_date=run_date,
        template_type=template_type,
        reading_minutes=reading_minutes,
        url_path=url_path,
        canonical_url=canonical_url,
        og_image_url=og_image_url,
        svg_asset_path=svg_asset_path,
    )
    return article_html, post_meta


def render_blog_index_html(posts: Sequence[StaticPostMeta], config: AppConfig) -> str:
    """Renderiza /blog/index.html con tarjetas, filtro por clúster y JSON-LD Blog + ExerciseGym."""
    base_url = _resolve_site_base_url(config)
    studio = config.studio
    og_image_url = _resolve_default_og_image(config)
    blog_url = f"{base_url}/blog/"
    wa_url = _build_whatsapp_trial_url(config, "blog-inicio", "PRUEBA")
    gtag_html = _render_gtag_snippet(config)

    sorted_posts = sorted(posts, key=lambda p: (p.published_date, p.slug), reverse=True)
    clusters: dict[str, str] = {}
    for p in sorted_posts:
        clusters.setdefault(p.cluster, p.cluster_nombre)

    filter_buttons = ['<button class="filter-btn active" type="button" data-cluster="all">Todos</button>']
    for cid, cname in clusters.items():
        filter_buttons.append(
            f'<button class="filter-btn" type="button" data-cluster="{_esc(cid)}">{_esc(cname)}</button>'
        )

    cards: list[str] = []
    for p in sorted_posts:
        cards.append(
            f'<article class="card" data-cluster="{_esc(p.cluster)}">\n'
            f'  <span class="badge">{_esc(p.cluster_nombre)}</span>\n'
            f'  <h2><a href="{_esc(p.url_path)}">{_esc(p.title)}</a></h2>\n'
            f'  <p>{_esc(p.meta_description)}</p>\n'
            '  <div class="card-meta">\n'
            f'    <span>{_esc(p.published_date)}</span>\n'
            f'    <span>~{p.reading_minutes} min · <a href="{_esc(p.url_path)}">Leer guía →</a></span>\n'
            "  </div>\n"
            "</article>"
        )

    graph = [
        _build_studio_json_ld(config, base_url, og_image_url),
        {
            "@type": "Blog",
            "@id": f"{blog_url}#blog",
            "name": f"Blog de Spinning y Bienestar | {studio.nombre}",
            "description": f"Guías prácticas de spinning, técnica, salud y comunidad presencial en {studio.colonia}, {studio.ciudad}.",
            "url": blog_url,
            "inLanguage": "es-MX",
            "publisher": {"@id": f"{base_url}/#studio"},
        },
    ]
    json_ld_str = _safe_json_ld({"@context": "https://schema.org", "@graph": graph})

    return f"""<!DOCTYPE html>
<html lang="es-MX">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Blog de Spinning en {_esc(studio.colonia)} | {_esc(studio.nombre)}</title>
<meta name="description" content="Guías prácticas de spinning para principiantes, ajuste de bici, quema calórica y consejos locales en {_esc(studio.colonia)}, {_esc(studio.ciudad)}.">
<meta name="theme-color" content="#07090e">
<link rel="canonical" href="{_esc(blog_url)}">
<meta property="og:type" content="website">
<meta property="og:locale" content="es_MX">
<meta property="og:site_name" content="{_esc(studio.nombre)}">
<meta property="og:title" content="Blog de Spinning | {_esc(studio.nombre)}">
<meta property="og:description" content="Artículos, infografías y consejos prácticos para disfrutar tu clase presencial de spinning en {_esc(studio.colonia)}.">
<meta property="og:url" content="{_esc(blog_url)}">
<meta property="og:image" content="{_esc(og_image_url)}">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600;700&family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
{gtag_html}
<script type="application/ld+json">
{json_ld_str}
</script>
<style>
{_shared_css()}
</style>
</head>
<body>
<div class="top-promo">Promoción en {_esc(studio.colonia)}: {_esc(studio.oferta_primera_clase)}</div>
<header class="navbar">
  <div class="nav-inner">
    <a class="brand" href="/">Club <span>Spinning</span></a>
    <nav class="nav-links" aria-label="Navegación principal">
      <a href="/">Inicio</a>
      <a href="/#horarios">Horarios</a>
      <a href="/#planes">Membresías</a>
      <a href="/#ubicacion">Ubicación</a>
      <a href="/blog/" class="active">Blog</a>
      <a class="btn-wa btn-nav" href="{_esc(wa_url)}" target="_blank" rel="noopener">Clase Gratis</a>
    </nav>
  </div>
</header>

<main class="wrap-wide">
  <span class="badge">Guías de Spinning · {_esc(studio.colonia)}</span>
  <h1>Blog de {_esc(studio.nombre)}</h1>
  <p style="max-width:680px; color:#94a3b8;">
    Artículos claros, infografías y consejos prácticos para empezar sin miedo, mejorar tu técnica y aprovechar al máximo tus {_esc(studio.duracion_clase_min)} minutos sobre la bici.
  </p>

  <div class="filter-bar" role="group" aria-label="Filtrar artículos por tema">
    {"".join(filter_buttons)}
  </div>

  <section class="grid" id="blog-grid" aria-label="Artículos publicados">
    {"".join(cards) if cards else '<p>Próximamente nuevos artículos de spinning.</p>'}
  </section>

  <section class="cta-card" style="margin-top:42px;">
    <h2>¿Listo para pasar de la lectura a tu primera rodada?</h2>
    <p>{_esc(studio.oferta_primera_clase)} en {_esc(studio.direccion)}. Grupos exclusivos de máximo {_esc(studio.capacidad_bicis)} bicis.</p>
    <div class="cta-actions">
      <a class="btn-wa" href="{_esc(wa_url)}" target="_blank" rel="noopener">Apartar mi 1ra Clase Gratis por WhatsApp</a>
      <a class="btn-secondary" href="/">Ver horarios disponibles</a>
    </div>
  </section>
</main>

<footer>
  <p style="margin-bottom:8px; font-weight:600; color:#cbd5e1;">{_esc(studio.nombre)} · {_esc(studio.direccion)}</p>
  <p>
    <a href="/">Inicio</a> &nbsp;·&nbsp;
    <a href="/blog/">Blog</a> &nbsp;·&nbsp;
    <a href="/terminos.html">Términos y condiciones</a> &nbsp;·&nbsp;
    <a href="/privacidad.html">Aviso de privacidad</a>
  </p>
</footer>

<script>
(function(){{
  var btns = document.querySelectorAll('.filter-btn');
  var cards = document.querySelectorAll('#blog-grid .card');
  btns.forEach(function(btn){{
    btn.addEventListener('click', function(){{
      var target = btn.getAttribute('data-cluster');
      btns.forEach(function(b){{ b.classList.remove('active'); }});
      btn.classList.add('active');
      cards.forEach(function(c){{
        c.style.display = (target === 'all' || c.getAttribute('data-cluster') === target) ? '' : 'none';
      }});
    }});
  }});
}})();
</script>
</body>
</html>
"""


def render_sitemap_xml(
    site_url: str,
    posts: Sequence[StaticPostMeta],
    *,
    last_mod_default: str,
    extra_paths: Sequence[tuple[str, str, str]] = (
        ("/", "weekly", "1.0"),
        ("/blog/", "daily", "0.9"),
        ("/terminos.html", "yearly", "0.3"),
        ("/privacidad.html", "yearly", "0.3"),
    ),
) -> str:
    """Genera sitemap.xml válido (protocolo sitemaps.org 0.9)."""
    base = site_url.rstrip("/")
    urlset = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")

    seen: set[str] = set()
    for rel_path, freq, prio in extra_paths:
        loc = f"{base}{rel_path}"
        if loc in seen:
            continue
        seen.add(loc)
        u = ET.SubElement(urlset, "url")
        ET.SubElement(u, "loc").text = loc
        ET.SubElement(u, "lastmod").text = last_mod_default
        ET.SubElement(u, "changefreq").text = freq
        ET.SubElement(u, "priority").text = prio

    for post in sorted(posts, key=lambda p: (p.published_date, p.slug), reverse=True):
        loc = f"{base}{post.url_path}"
        if loc in seen:
            continue
        seen.add(loc)
        u = ET.SubElement(urlset, "url")
        ET.SubElement(u, "loc").text = loc
        ET.SubElement(u, "lastmod").text = post.modified_date or post.published_date or last_mod_default
        ET.SubElement(u, "changefreq").text = "monthly"
        ET.SubElement(u, "priority").text = "0.8"

    ET.indent(urlset, space="  ")
    xml_body = ET.tostring(urlset, encoding="unicode", xml_declaration=False)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_body + "\n"


def render_robots_txt(site_url: str) -> str:
    base = site_url.rstrip("/")
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )


def render_cloudflare_headers() -> str:
    """Archivo _headers de Cloudflare Pages: seguridad HTTP + caché edge agresivo para estáticos."""
    return """/*
  Strict-Transport-Security: max-age=31536000; includeSubDomains; preload
  X-Content-Type-Options: nosniff
  X-Frame-Options: SAMEORIGIN
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=()

/*.html
  Cache-Control: public, max-age=300, stale-while-revalidate=86400

/blog/*
  Cache-Control: public, max-age=300, stale-while-revalidate=86400

/sitemap.xml
  Cache-Control: public, max-age=3600

/robots.txt
  Cache-Control: public, max-age=3600

/*.jpg
  Cache-Control: public, max-age=31536000, immutable

/*.jpeg
  Cache-Control: public, max-age=31536000, immutable

/*.webp
  Cache-Control: public, max-age=31536000, immutable

/*.svg
  Cache-Control: public, max-age=31536000, immutable

/*.mp4
  Cache-Control: public, max-age=86400
"""


def load_site_manifest(site_dir: Path) -> list[StaticPostMeta]:
    manifest_path = Path(site_dir) / "blog" / MANIFEST_FILENAME
    if not manifest_path.exists():
        return []
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SiteBuildError(f"Manifiesto de blog corrupto '{manifest_path}': {exc}") from exc
    posts_raw = raw.get("posts") if isinstance(raw, Mapping) else None
    if not isinstance(posts_raw, list):
        return []
    return [StaticPostMeta.from_dict(item) for item in posts_raw if isinstance(item, Mapping)]


def save_site_manifest(site_dir: Path, posts: Sequence[StaticPostMeta]) -> Path:
    manifest_path = Path(site_dir) / "blog" / MANIFEST_FILENAME
    payload = {
        "schema_version": "1.0",
        "posts": [p.to_dict() for p in sorted(posts, key=lambda x: (x.published_date, x.slug), reverse=True)],
    }
    atomic_write_text(manifest_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest_path


def _write_site_scaffolding(
    site_dir: Path,
    posts: Sequence[StaticPostMeta],
    config: AppConfig,
    run_date: str,
) -> tuple[Path, Path, Path, Path, Path]:
    site_dir = Path(site_dir)
    base_url = _resolve_site_base_url(config)
    blog_index_path = site_dir / "blog" / "index.html"
    sitemap_path = site_dir / "sitemap.xml"
    robots_path = site_dir / "robots.txt"
    headers_path = site_dir / "_headers"

    extra_paths: list[tuple[str, str, str]] = [("/", "weekly", "1.0"), ("/blog/", "daily", "0.9")]
    if (site_dir / "terminos.html").exists():
        extra_paths.append(("/terminos.html", "yearly", "0.3"))
    if (site_dir / "privacidad.html").exists():
        extra_paths.append(("/privacidad.html", "yearly", "0.3"))

    atomic_write_text(blog_index_path, render_blog_index_html(posts, config), encoding="utf-8")
    atomic_write_text(
        sitemap_path,
        render_sitemap_xml(base_url, posts, last_mod_default=run_date, extra_paths=extra_paths),
        encoding="utf-8",
    )
    atomic_write_text(robots_path, render_robots_txt(base_url), encoding="utf-8")
    atomic_write_text(headers_path, render_cloudflare_headers(), encoding="utf-8")
    manifest_path = save_site_manifest(site_dir, posts)
    return blog_index_path, sitemap_path, robots_path, headers_path, manifest_path


def build_article_into_site(
    deliverable: Deliverable,
    topic: Mapping[str, Any],
    config: AppConfig,
    site_dir: Path,
    run_date: str,
) -> SiteBuildResult:
    """Agrega o actualiza un artículo HTML en ``site_dir/blog/<slug>/index.html`` y regenera índices/SEO."""
    site_dir = Path(site_dir)
    existing = load_site_manifest(site_dir)
    article_html, meta = render_article_html(deliverable, topic, config, run_date, related_posts=existing)

    article_path = site_dir / "blog" / meta.slug / "index.html"
    atomic_write_text(article_path, article_html, encoding="utf-8")
    written_paths = [article_path]

    if deliverable.svg_infographic:
        svg_path = site_dir / "blog" / "assets" / f"{meta.slug}.svg"
        atomic_write_text(svg_path, deliverable.svg_infographic, encoding="utf-8")
        written_paths.append(svg_path)

    merged: dict[str, StaticPostMeta] = {p.slug: p for p in existing}
    if meta.slug in merged:
        prev = merged[meta.slug]
        meta = StaticPostMeta(
            topic_id=meta.topic_id,
            slug=meta.slug,
            title=meta.title,
            meta_description=meta.meta_description,
            cluster=meta.cluster,
            cluster_nombre=meta.cluster_nombre,
            published_date=prev.published_date or meta.published_date,
            modified_date=run_date,
            template_type=meta.template_type,
            reading_minutes=meta.reading_minutes,
            url_path=meta.url_path,
            canonical_url=meta.canonical_url,
            og_image_url=meta.og_image_url,
            svg_asset_path=meta.svg_asset_path,
        )
    merged[meta.slug] = meta
    all_posts = list(merged.values())

    blog_index, sitemap, robots, headers, manifest = _write_site_scaffolding(
        site_dir, all_posts, config, run_date
    )
    return SiteBuildResult(
        site_dir=site_dir,
        article_paths=written_paths,
        blog_index_path=blog_index,
        sitemap_path=sitemap,
        robots_path=robots,
        headers_path=headers,
        manifest_path=manifest,
        total_posts=len(all_posts),
    )


def build_site_from_topics(
    topics: Sequence[Mapping[str, Any]],
    deliverables: Sequence[Deliverable],
    config: AppConfig,
    site_dir: Path,
    run_date: str | date,
) -> SiteBuildResult:
    """Construye en lote un conjunto de artículos estáticos en ``site_dir`` de forma idempotente."""
    run_date_str = run_date.isoformat() if isinstance(run_date, date) else str(run_date)
    site_dir = Path(site_dir)
    existing = {p.slug: p for p in load_site_manifest(site_dir)}
    written_paths: list[Path] = []

    if len(topics) != len(deliverables):
        raise SiteBuildError("topics y deliverables deben tener la misma longitud")

    for topic, deliv in zip(topics, deliverables):
        related = list(existing.values())
        article_html, meta = render_article_html(deliv, topic, config, run_date_str, related_posts=related)
        article_path = site_dir / "blog" / meta.slug / "index.html"
        atomic_write_text(article_path, article_html, encoding="utf-8")
        written_paths.append(article_path)
        if deliv.svg_infographic:
            svg_path = site_dir / "blog" / "assets" / f"{meta.slug}.svg"
            atomic_write_text(svg_path, deliv.svg_infographic, encoding="utf-8")
            written_paths.append(svg_path)
        existing[meta.slug] = meta

    all_posts = list(existing.values())
    # Segunda pasada para que cada artículo tenga enlaces cruzados actualizados
    for topic, deliv in zip(topics, deliverables):
        article_html, meta = render_article_html(deliv, topic, config, run_date_str, related_posts=all_posts)
        article_path = site_dir / "blog" / meta.slug / "index.html"
        atomic_write_text(article_path, article_html, encoding="utf-8")

    blog_index, sitemap, robots, headers, manifest = _write_site_scaffolding(
        site_dir, all_posts, config, run_date_str
    )
    return SiteBuildResult(
        site_dir=site_dir,
        article_paths=written_paths,
        blog_index_path=blog_index,
        sitemap_path=sitemap,
        robots_path=robots,
        headers_path=headers,
        manifest_path=manifest,
        total_posts=len(all_posts),
    )
