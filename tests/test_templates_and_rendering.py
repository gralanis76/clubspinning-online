"""Pruebas exhaustivas de plantillas, renderizado, UTM, SVG XML y límites Meta/WordPress."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import re
import urllib.parse
import xml.etree.ElementTree as ET

import pytest

from automation.cadence_engine import ScheduledTask
from automation.config_loader import load_config
from automation.content_generator import (
    Deliverable,
    LEAKED_TOKEN_RE,
    PlatformConstraintError,
    STUB_RE,
    TemplateRenderError,
    build_template_context,
    generate_deliverable,
    load_backlog,
    markdown_to_basic_html,
    render_template_text,
    validate_platform_constraints,
)
from automation.kpi_reporter import compute_kpi_summary, load_metrics
from automation.validators import check_python_syntax_and_stdlib, check_templates


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = PROJECT_ROOT / "templates"


def test_all_templates_discovered_and_rendered_cleanly() -> None:
    expected_files = {
        "wordpress/articulo_educativo.md",
        "wordpress/post_infografia.md",
        "wordpress/post_video.md",
        "wordpress/infografia_base.svg",
        "instagram/reel_script.md",
        "instagram/carousel_slides.md",
        "instagram/stories_diarias.md",
        "instagram/caption_local.md",
        "facebook/post_comunidad_local.md",
        "facebook/evento_rodada.md",
        "facebook/post_articulo_blog.md",
        "prompts/prompt_diario_agente.md",
        "prompts/prompt_articulo_wp.md",
        "prompts/prompt_atomizador_social.md",
        "prompts/prompt_reporte_semanal.md",
    }
    discovered = {
        p.relative_to(TEMPLATES_DIR).as_posix()
        for p in TEMPLATES_DIR.rglob("*")
        if p.is_file()
    }
    assert expected_files == discovered

    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    metrics = load_metrics(PROJECT_ROOT / "data" / "sample_metrics.json")
    kpi = compute_kpi_summary(metrics, date(2026, 11, 24))

    for topic in backlog:
        ctx = build_template_context(topic, cfg, run_date="2026-11-24")
        kpi_ctx = {
            **ctx,
            "semana_inicio": str(metrics["semana_inicio"]),
            "semana_fin": str(metrics["semana_fin"]),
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
        for rel_name in sorted(discovered):
            raw = (TEMPLATES_DIR / rel_name).read_text(encoding="utf-8-sig")
            assert not STUB_RE.search(raw), f"Stub detectado en plantilla {rel_name}"
            is_svg = rel_name.endswith(".svg")
            rendered = render_template_text(
                raw,
                kpi_ctx if rel_name.endswith("prompt_reporte_semanal.md") else ctx,
                escape_html=is_svg,
            )
            assert rendered.strip()
            assert not LEAKED_TOKEN_RE.search(rendered), f"Token filtrado en {rel_name}"
            assert not STUB_RE.search(rendered), f"Stub filtrado en {rel_name}"


def test_infografia_svg_valid_xml() -> None:
    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    svg_tpl = (TEMPLATES_DIR / "wordpress" / "infografia_base.svg").read_text(encoding="utf-8-sig")
    for topic in backlog:
        ctx = build_template_context(topic, cfg, run_date="2026-11-24")
        rendered_svg = render_template_text(svg_tpl, ctx, escape_html=True)
        root = ET.fromstring(rendered_svg)
        assert root.tag.endswith("svg")
        assert cfg.studio.nombre in rendered_svg
        assert not LEAKED_TOKEN_RE.search(rendered_svg)


def test_strict_missing_variable_fails_fast() -> None:
    with pytest.raises(TemplateRenderError, match="missing_var"):
        render_template_text("Hola {{studio_nombre}} {{missing_var}}", {"studio_nombre": "Club Spinning"})


def test_utm_parameters_and_physical_studio_cta() -> None:
    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    topic = backlog[0]

    checks = [
        ("wp", "articulo_principal", "wordpress/post_infografia.md"),
        ("ig", "feed_principal", "instagram/carousel_slides.md"),
        ("ig", "feed_principal", "instagram/reel_script.md"),
        ("ig", "stories_diarias", "instagram/stories_diarias.md"),
        ("fb", "publicacion_diaria", "facebook/post_articulo_blog.md"),
    ]
    for channel, slot, tpl_name in checks:
        task = ScheduledTask(
            idempotency_key=f"2026-11-24:{channel}:{slot}",
            run_date="2026-11-24",
            channel=channel,
            slot=slot,
            template_name=tpl_name,
            topic_id=topic["id"],
            linked_wp_topic_id=topic["id"],
            requires_human_checkpoint=True,
            checkpoint_note="",
        )
        deliv = generate_deliverable(task, topic, cfg, TEMPLATES_DIR)
        assert deliv.utm_url.startswith("https://clubspinning.online")
        parsed = urllib.parse.urlsplit(deliv.utm_url)
        qs = urllib.parse.parse_qs(parsed.query)
        assert "utm_source" in qs and qs["utm_source"][0]
        assert "utm_medium" in qs and qs["utm_medium"][0] == "organic"
        assert "utm_campaign" in qs and qs["utm_campaign"][0] == topic["slug"]
        assert " " not in deliv.utm_url

        body_lower = deliv.preview_markdown.lower()
        assert cfg.studio.colonia.lower() in body_lower
        assert any(kw in body_lower for kw in ("clase muestra", "clase de prueba", "primera rodada", "bici"))


def _dummy_deliverable(channel: str, payload: dict) -> Deliverable:
    task = ScheduledTask(
        idempotency_key=f"2026-11-24:{channel}:test",
        run_date="2026-11-24",
        channel=channel,
        slot="test",
        template_name="test.md",
        topic_id="spin-001",
        linked_wp_topic_id=None,
        requires_human_checkpoint=False,
        checkpoint_note="",
    )
    return Deliverable(
        task=task,
        channel=channel,
        slot="test",
        title="Test",
        slug="test-slug",
        preview_markdown="Test",
        api_payload=payload,
        utm_url="https://clubspinning.online/clase-prueba",
    )


def test_instagram_constraint_rejections_and_boundaries() -> None:
    # Límites válidos exactos: 2,200 chars, 30 hashtags, 20 menciones, 10 hijos JPEG HTTPS
    valid_carousel = _dummy_deliverable(
        "ig",
        {
            "media_type": "CAROUSEL",
            "children": [
                {"image_url": f"https://clubspinning.online/wp-content/uploads/s{i}.jpg", "alt_text": "Ok"}
                for i in range(10)
            ],
            "caption": (" ".join(f"#tag{i}" for i in range(30)) + " " + " ".join(f"@user{i}" for i in range(20))).ljust(2200, "a"),
        },
    )
    validate_platform_constraints(valid_carousel)

    # (a) Caption 2,201 chars
    with pytest.raises(PlatformConstraintError, match="2,200"):
        validate_platform_constraints(
            _dummy_deliverable(
                "ig",
                {
                    "media_type": "IMAGE",
                    "image_url": "https://clubspinning.online/img.jpg",
                    "caption": "a" * 2201,
                },
            )
        )

    # (b) 31 hashtags
    with pytest.raises(PlatformConstraintError, match="30 hashtags"):
        validate_platform_constraints(
            _dummy_deliverable(
                "ig",
                {
                    "media_type": "IMAGE",
                    "image_url": "https://clubspinning.online/img.jpg",
                    "caption": " ".join(f"#h{i}" for i in range(31)),
                },
            )
        )

    # (c) 21 menciones
    with pytest.raises(PlatformConstraintError, match="20 @menciones"):
        validate_platform_constraints(
            _dummy_deliverable(
                "ig",
                {
                    "media_type": "IMAGE",
                    "image_url": "https://clubspinning.online/img.jpg",
                    "caption": " ".join(f"@m{i}" for i in range(21)),
                },
            )
        )

    # (d) Carrusel con 11 hijos y con 1 hijo
    for n_items in (1, 11):
        with pytest.raises(PlatformConstraintError, match="2 y 10"):
            validate_platform_constraints(
                _dummy_deliverable(
                    "ig",
                    {
                        "media_type": "CAROUSEL",
                        "children": [
                            {"image_url": f"https://clubspinning.online/s{i}.jpg"} for i in range(n_items)
                        ],
                        "caption": "Ok",
                    },
                )
            )

    # (e) .png o http:// en image_url
    for bad_url in ("https://clubspinning.online/img.png", "http://clubspinning.online/img.jpg"):
        with pytest.raises(PlatformConstraintError):
            validate_platform_constraints(
                _dummy_deliverable("ig", {"media_type": "IMAGE", "image_url": bad_url, "caption": "Ok"})
            )

    # (f) alt_text en REELS y STORIES
    with pytest.raises(PlatformConstraintError, match="REELS"):
        validate_platform_constraints(
            _dummy_deliverable(
                "ig",
                {
                    "media_type": "REELS",
                    "video_url": "https://clubspinning.online/reel.mp4",
                    "alt_text": "No permitido",
                },
            )
        )
    with pytest.raises(PlatformConstraintError, match="STORIES"):
        validate_platform_constraints(
            _dummy_deliverable(
                "ig",
                {
                    "media_type": "STORIES",
                    "image_url": "https://clubspinning.online/story.jpg",
                    "alt_text": "No permitido",
                },
            )
        )

    # (g) Programación nativa prohibida en IG
    with pytest.raises(PlatformConstraintError, match="no soporta"):
        validate_platform_constraints(
            _dummy_deliverable(
                "ig",
                {
                    "media_type": "IMAGE",
                    "image_url": "https://clubspinning.online/img.jpg",
                    "published": False,
                    "scheduled_publish_time": 1800000000,
                },
            )
        )


def test_facebook_scheduling_window_validation() -> None:
    now_ts = 1_760_000_000
    # Válido: +1 hora
    validate_platform_constraints(
        _dummy_deliverable(
            "fb",
            {"endpoint": "feed", "message": "Hola", "published": False, "scheduled_publish_time": now_ts + 3600},
        ),
        now_ts=now_ts,
    )

    # (a) < 10 min
    with pytest.raises(PlatformConstraintError, match="ventana"):
        validate_platform_constraints(
            _dummy_deliverable(
                "fb",
                {"endpoint": "feed", "message": "Hola", "published": False, "scheduled_publish_time": now_ts + 599},
            ),
            now_ts=now_ts,
        )

    # (b) > 30 días
    with pytest.raises(PlatformConstraintError, match="ventana"):
        validate_platform_constraints(
            _dummy_deliverable(
                "fb",
                {
                    "endpoint": "feed",
                    "message": "Hola",
                    "published": False,
                    "scheduled_publish_time": now_ts + 30 * 86400 + 60,
                },
            ),
            now_ts=now_ts,
        )

    # (c) Milisegundos
    with pytest.raises(PlatformConstraintError, match="milisegundos"):
        validate_platform_constraints(
            _dummy_deliverable(
                "fb",
                {
                    "endpoint": "feed",
                    "message": "Hola",
                    "published": False,
                    "scheduled_publish_time": (now_ts + 3600) * 1000,
                },
            ),
            now_ts=now_ts,
        )


def test_wordpress_payload_validation() -> None:
    # Válido
    validate_platform_constraints(
        _dummy_deliverable(
            "wp",
            {"wp_base_url": "https://clubspinning.online", "status": "draft", "categories": [2], "tags": [10]},
        )
    )
    # Status inválido
    with pytest.raises(PlatformConstraintError, match="Estado WordPress"):
        validate_platform_constraints(
            _dummy_deliverable(
                "wp",
                {"wp_base_url": "https://clubspinning.online", "status": "archived", "categories": [2]},
            )
        )
    # Categorías string en lugar de int
    with pytest.raises(PlatformConstraintError, match="list\\[int\\]"):
        validate_platform_constraints(
            _dummy_deliverable(
                "wp",
                {"wp_base_url": "https://clubspinning.online", "status": "draft", "categories": ["fitness"]},
            )
        )
    # HTTP en lugar de HTTPS
    with pytest.raises(PlatformConstraintError, match="HTTPS"):
        validate_platform_constraints(
            _dummy_deliverable(
                "wp",
                {"wp_base_url": "http://clubspinning.online", "status": "draft", "categories": [2]},
            )
        )


def test_carousel_urls_derive_year_month_from_run_date() -> None:
    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    topic = backlog[0]
    task = ScheduledTask(
        idempotency_key="2027-02-15:ig:feed_principal",
        run_date="2027-02-15",
        channel="ig",
        slot="feed_principal",
        template_name="instagram/carousel_slides.md",
        topic_id=topic["id"],
        linked_wp_topic_id=None,
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    deliv = generate_deliverable(task, topic, cfg, TEMPLATES_DIR)
    for child in deliv.api_payload["children"]:
        assert "/2027/02/" in child["image_url"]
        assert "/2026/11/" not in child["image_url"]


def test_markdown_to_basic_html_renders_italic_and_pipe_tables_safely() -> None:
    md = (
        "Texto con **negrita** y *cursiva* más <script>alert(1)</script>.\n\n"
        "| Paso | Clave | Acción |\n"
        "|---|---|---|\n"
        "| 1 | *Altura* | Ajustar a la cadera |\n"
        "| 2 | **Manubrio** | <unsafe> |\n"
    )
    rendered = markdown_to_basic_html(md)
    assert "<strong>negrita</strong>" in rendered
    assert "<em>cursiva</em>" in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "<script>" not in rendered
    assert "<table><thead><tr><th>Paso</th><th>Clave</th><th>Acción</th></tr></thead>" in rendered
    assert "<tbody><tr><td>1</td><td><em>Altura</em></td><td>Ajustar a la cadera</td></tr>" in rendered
    assert "<tr><td>2</td><td><strong>Manubrio</strong></td><td>&lt;unsafe&gt;</td></tr></tbody></table>" in rendered


def test_validator_rejects_any_non_stdlib_import_in_automation(tmp_path: Path) -> None:
    auto_dir = tmp_path / "automation"
    tests_dir = tmp_path / "tests"
    auto_dir.mkdir()
    tests_dir.mkdir()
    (auto_dir / "__init__.py").write_text("", encoding="utf-8")
    (auto_dir / "bad_mod.py").write_text("import pillow\n", encoding="utf-8")
    res = check_python_syntax_and_stdlib(tmp_path)
    assert not res.passed
    assert "pillow" in res.details


def test_check_templates_validates_all_topics_not_just_first() -> None:
    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    assert len(backlog) >= 2

    # Verificar que post_infografia.md produce <table> y <em> reales en html_body
    task = ScheduledTask(
        idempotency_key="2026-11-24:wp:articulo_principal",
        run_date="2026-11-24",
        channel="wp",
        slot="articulo_principal",
        template_name="wordpress/post_infografia.md",
        topic_id=backlog[0]["id"],
        linked_wp_topic_id=backlog[0]["id"],
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    deliv = generate_deliverable(task, backlog[0], cfg, TEMPLATES_DIR)
    assert deliv.html_body is not None
    assert "<table><thead><tr>" in deliv.html_body
    assert "<em>Dato clave:</em>" in deliv.html_body

    # Mutar el segundo tema con un marcador prohibido para confirmar que check_templates recorre todo el backlog
    broken_backlog = [dict(t) for t in backlog]
    broken_backlog[1] = {**broken_backlog[1], "titulo": "Guía [COMPLETAR]"}
    res = check_templates(TEMPLATES_DIR, cfg, broken_backlog, PROJECT_ROOT / "data")
    assert not res.passed
    assert broken_backlog[1]["id"] in res.details
