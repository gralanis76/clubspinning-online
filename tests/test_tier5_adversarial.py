"""Suite adversarial Tier 5 (caja blanca): remediación de hallazgos y cobertura de ramas límite."""

from __future__ import annotations

import copy
from datetime import date
import io
import json
import math
import os
from pathlib import Path
import shutil
import urllib.error
import urllib.parse
import urllib.request

import pytest

from automation.cadence_engine import (
    CadenceState,
    ScheduledTask,
    StateError,
    atomic_write_text,
    compute_due_tasks,
    is_wp_due,
    load_state,
    mark_task_executed,
    select_topic,
)
from automation.cli import main as cli_main
from automation.config_loader import (
    ConfigError,
    SecretInConfigError,
    is_placeholder_value,
    is_safe_identifier,
    load_config,
    normalize_weekday,
    parse_dotenv,
    scan_dict_for_embedded_secrets,
)
from automation.content_generator import (
    Deliverable,
    PlatformConstraintError,
    TemplateRenderError,
    build_template_context,
    build_utm_url,
    generate_deliverable,
    load_backlog,
    markdown_to_basic_html,
    validate_platform_constraints,
)
from automation.kpi_reporter import (
    MetricsError,
    compute_kpi_summary,
    load_metrics,
)
from automation.publishers import (
    DryRunPublisher,
    LiveGuardError,
    LivePublisher,
    PublishContext,
    PublishError,
    _safe_filename,
    _write_artifacts_and_audit,
    redact_data,
    redact_text,
    verify_live_guard,
)
from automation.validators import (
    check_data_files,
    check_python_syntax_and_stdlib,
    check_templates,
    check_toml_and_configs,
    scan_workspace_secrets,
    validate_workspace,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class _FakeResponse:
    def __init__(self, body: str | dict[str, object]) -> None:
        raw = body if isinstance(body, str) else json.dumps(body)
        self._bytes = raw.encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None


def _setup_staged_workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    ws.mkdir()
    for d in ("automation", "config", "data", "templates", "tests"):
        shutil.copytree(
            PROJECT_ROOT / d,
            ws / d,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc"),
        )
    for f in ("pyproject.toml", ".env.example", ".gitignore"):
        shutil.copy2(PROJECT_ROOT / f, ws / f)
    return ws


def _live_env(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> dict[str, str]:
    values = {
        "ALLOW_LIVE_PUBLISH": "true",
        "WP_BASE_URL": "https://clubspinning.online",
        "WP_USERNAME": "club_bot",
        "WP_APP_PASSWORD": "SYNTHETIC_WpAppPass999",
        "WP_DEFAULT_STATUS": "draft",
        "META_IG_USER_ID": "17841499887766",
        "META_PAGE_ID": "100000000000123",
        "META_ACCESS_TOKEN": "EAA" + "SyntheticMetaToken1234567890",
    }
    values.update(overrides)
    for k, v in values.items():
        monkeypatch.setenv(k, v)
    return values


# ---------------------------------------------------------------------------
# F10 & F11 — Limpieza del workspace y precisión de docs/03
# ---------------------------------------------------------------------------


def test_t5_workspace_cleanliness_and_doc03_precision() -> None:
    for forbidden in ("v", "outbox", "state", ".env"):
        assert not (PROJECT_ROOT / forbidden).exists(), f"Directorio/archivo residual presente: {forbidden}"

    doc03 = (PROJECT_ROOT / "docs" / "03_estrategia_automatizaciones_agente.md").read_text(encoding="utf-8")
    assert "23 variables `kpi_fields`" not in doc03
    assert "21" in doc03 and "kpi_fields" in doc03 and "base_ctx" in doc03
    assert "stdlib-only` en `automation/`" in doc03


# ---------------------------------------------------------------------------
# F2 & F12 — _inline_md_to_html XSS, anidación, code spans y markdown_to_basic_html
# ---------------------------------------------------------------------------


def test_t5_inline_md_html_xss_breakout_nested_and_code_protection() -> None:
    xss_html = markdown_to_basic_html('[click](https://evil.com/"onclick="alert(1))')
    assert '"onclick=' not in xss_html
    assert '&quot;onclick=&quot;' in xss_html

    amp_html = markdown_to_basic_html(
        '[utm](https://clubspinning.online/?utm_source=wp&utm_medium=organic&x="1")'
    )
    assert "&amp;amp;" not in amp_html
    assert "utm_source=wp&amp;utm_medium=organic&amp;x=&quot;1&quot;" in amp_html

    nested_1 = markdown_to_basic_html("**bold *italic* bold**")
    assert nested_1 == "<p><strong>bold <em>italic</em> bold</strong></p>"

    nested_2 = markdown_to_basic_html("*italic **bold** italic*")
    assert nested_2 == "<p><em>italic <strong>bold</strong> italic</em></p>"

    code_protected = markdown_to_basic_html("Usa `*no_italic*` y `**no_bold**` y `[no](https://x.com)`")
    assert "<code>*no_italic*</code>" in code_protected
    assert "<code>**no_bold**</code>" in code_protected
    assert "<code>[no](https://x.com)</code>" in code_protected

    url_stars = markdown_to_basic_html("[ver](https://example.com/a*b*c)")
    assert 'href="https://example.com/a*b*c"' in url_stars
    assert "<em>" not in url_stars

    url_ticks = markdown_to_basic_html("[ver](https://example.com/a`b`c)")
    assert 'href="https://example.com/a`b`c"' in url_ticks
    assert "<code>" not in url_ticks

    code_in_link = markdown_to_basic_html("[**`code` link**](https://example.com/ok)")
    assert '<a href="https://example.com/ok" rel="noopener noreferrer"><strong><code>code</code> link</strong></a>' in code_in_link


def test_t5_markdown_to_basic_html_lists_blockquote_and_comments() -> None:
    md = (
        "<!-- comentario interno -->\n"
        "- uno\n"
        "1. primero\n"
        "2. segundo\n"
        "- dos\n\n"
        "> Cita con *énfasis*\n"
    )
    rendered = markdown_to_basic_html(md)
    assert "comentario interno" not in rendered
    assert "<ul>\n<li>uno</li>\n</ul>\n<ol>\n<li>primero</li>\n<li>segundo</li>\n</ol>\n<ul>\n<li>dos</li>\n</ul>" in rendered
    assert "<blockquote><p>Cita con <em>énfasis</em></p></blockquote>" in rendered


# ---------------------------------------------------------------------------
# F9 & F12 — Validación netloc de URLs y whatsapp_cta_url
# ---------------------------------------------------------------------------


def _make_deliverable(channel: str, payload: dict[str, object], *, utm_url: str = "https://clubspinning.online/ok") -> Deliverable:
    task = ScheduledTask(
        idempotency_key=f"2026-11-24:{channel}:slot",
        run_date="2026-11-24",
        channel=channel,
        slot="slot",
        template_name="test.md",
        topic_id="spin-001",
        linked_wp_topic_id=None,
        requires_human_checkpoint=False,
        checkpoint_note="",
    )
    return Deliverable(
        task=task,
        channel=channel,
        slot="slot",
        title="Test",
        slug="test",
        preview_markdown="Test",
        api_payload=payload,
        utm_url=utm_url,
    )


@pytest.mark.parametrize(
    ("channel", "payload"),
    [
        ("ig", {"media_type": "IMAGE", "image_url": "https:///img.jpg"}),
        ("ig", {"media_type": "REELS", "video_url": "https:///vid.mp4"}),
        ("ig", {"media_type": "REELS", "video_url": "https://clubspinning.online/v.mp4", "cover_url": "https:///cover.jpg"}),
        ("ig", {"media_type": "STORIES", "video_url": "https:///story.mp4"}),
        ("fb", {"endpoint": "feed", "link": "https:///post"}),
    ],
)
def test_t5_url_validation_rejects_empty_netloc(channel: str, payload: dict[str, object]) -> None:
    with pytest.raises(PlatformConstraintError):
        validate_platform_constraints(_make_deliverable(channel, payload))


def test_t5_whatsapp_cta_url_preserves_query_and_build_utm_url() -> None:
    cfg = load_config(PROJECT_ROOT / "config")
    studio_q = copy.copy(cfg.studio)
    object.__setattr__(studio_q, "whatsapp_url_base", "https://api.whatsapp.com/send?phone=525500000000")
    cfg_q = copy.copy(cfg)
    object.__setattr__(cfg_q, "studio", studio_q)

    backlog = load_backlog(PROJECT_ROOT / "data")
    ctx = build_template_context(backlog[0], cfg_q, run_date="2026-11-24")
    wa_url = ctx["whatsapp_cta_url"]
    assert wa_url.count("?") == 1
    assert "phone=525500000000&text=" in wa_url

    utm = build_utm_url(
        "https://clubspinning.online/blog?ref=home",
        "clase-prueba",
        "wp",
        "organic",
        "camp",
        content="top_cta",
    )
    parsed = urllib.parse.urlsplit(utm)
    qs = urllib.parse.parse_qs(parsed.query)
    assert parsed.path.endswith("/blog/clase-prueba/")
    assert qs["ref"] == ["home"]
    assert qs["utm_content"] == ["top_cta"]


# ---------------------------------------------------------------------------
# F5, F14 & F12 — WP status="future" + date_gmt, carousel 2..10, y validación plataforma
# ---------------------------------------------------------------------------


def test_t5_wp_future_status_date_gmt_forwarding_and_draft_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _live_env(monkeypatch, WP_DEFAULT_STATUS="future")
    cfg = load_config(PROJECT_ROOT / "config")
    topic = load_backlog(PROJECT_ROOT / "data")[0]

    # Fecha futura -> genera date_gmt UTC válido desde America/Mexico_City (07:30 -> 13:30Z)
    future_task = ScheduledTask(
        idempotency_key="2099-01-15:wp:articulo_principal",
        run_date="2099-01-15",
        channel="wp",
        slot="articulo_principal",
        template_name="wordpress/post_infografia.md",
        topic_id=topic["id"],
        linked_wp_topic_id=topic["id"],
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    deliv = generate_deliverable(future_task, topic, cfg, PROJECT_ROOT / "templates")
    assert deliv.api_payload["status"] == "future"
    assert deliv.api_payload["date_gmt"] == "2099-01-15T13:30:00Z"

    # DryRunPublisher conserva date_gmt en wp_create_post
    dry_res = DryRunPublisher().publish(
        deliv, PublishContext(config=cfg, out_dir=tmp_path / "dry", run_date="2099-01-15", live=False)
    )
    post_req = [r for r in dry_res.simulated_requests if r["step"] == "wp_create_post"][0]
    assert post_req["body"]["status"] == "future"
    assert post_req["body"]["date_gmt"] == "2099-01-15T13:30:00Z"

    # LivePublisher con allow_live_wp_publish=True envía date_gmt
    sent_bodies: list[dict[str, object]] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeResponse:
        sent_bodies.append(json.loads(req.data.decode("utf-8")))
        return _FakeResponse({"id": 901, "status": sent_bodies[-1]["status"]})

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    LivePublisher().publish(
        deliv,
        PublishContext(
            config=cfg,
            out_dir=tmp_path / "live_future",
            run_date="2099-01-15",
            live=True,
            allow_live_wp_publish=True,
        ),
    )
    assert sent_bodies[0]["status"] == "future"
    assert sent_bodies[0]["date_gmt"] == "2099-01-15T13:30:00Z"

    # LivePublisher con allow_live_wp_publish=False fuerza draft y omite date_gmt
    sent_bodies.clear()
    LivePublisher().publish(
        deliv,
        PublishContext(
            config=cfg,
            out_dir=tmp_path / "live_draft",
            run_date="2099-01-15",
            live=True,
            allow_live_wp_publish=False,
        ),
    )
    assert sent_bodies[0]["status"] == "draft"
    assert "date_gmt" not in sent_bodies[0]

    # Fecha pasada con WP_DEFAULT_STATUS=future falla validate_platform_constraints
    past_task = ScheduledTask(
        idempotency_key="2020-01-15:wp:articulo_principal",
        run_date="2020-01-15",
        channel="wp",
        slot="articulo_principal",
        template_name="wordpress/post_infografia.md",
        topic_id=topic["id"],
        linked_wp_topic_id=topic["id"],
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    with pytest.raises(PlatformConstraintError, match="futuro"):
        generate_deliverable(past_task, topic, cfg, PROJECT_ROOT / "templates")

    # Estado inválido en env cae a "draft"
    monkeypatch.setenv("WP_DEFAULT_STATUS", "bogus_status")
    cfg_fallback = load_config(PROJECT_ROOT / "config")
    deliv_fb = generate_deliverable(past_task, topic, cfg_fallback, PROJECT_ROOT / "templates")
    assert deliv_fb.api_payload["status"] == "draft"


def test_t5_platform_constraint_branches_wp_ig_fb() -> None:
    now_ts = 1_800_000_000
    # WP status="future" sin date_gmt, formato inválido, o pasado
    for bad_wp in (
        {"wp_base_url": "https://clubspinning.online", "status": "future"},
        {"wp_base_url": "https://clubspinning.online", "status": "future", "date_gmt": "not-iso"},
        {"wp_base_url": "https://clubspinning.online", "status": "future", "date_gmt": "2020-01-01T00:00:00"},
    ):
        with pytest.raises(PlatformConstraintError):
            validate_platform_constraints(_make_deliverable("wp", bad_wp), now_ts=now_ts)

    # IG STORIES con caption, REELS/STORIES sin URL o tipo inválido
    for bad_ig in (
        {"media_type": "STORIES", "image_url": "https://clubspinning.online/s.jpg", "caption": "Prohibido"},
        {"media_type": "STORIES"},
        {"media_type": "REELS", "video_url": "https://clubspinning.online/v.avi"},
        {"media_type": "UNKNOWN"},
        {"media_type": "CAROUSEL", "children": ["not-a-dict", "also-bad"]},
    ):
        with pytest.raises(PlatformConstraintError):
            validate_platform_constraints(_make_deliverable("ig", bad_ig), now_ts=now_ts)

    # FB endpoint inválido o scheduled_publish_time con published=True o tipo bool
    for bad_fb in (
        {"endpoint": "stories", "message": "x"},
        {"endpoint": "feed", "published": True, "scheduled_publish_time": now_ts + 3600},
        {"endpoint": "feed", "published": False, "scheduled_publish_time": True},
    ):
        with pytest.raises(PlatformConstraintError):
            validate_platform_constraints(_make_deliverable("fb", bad_fb), now_ts=now_ts)


def test_t5_carousel_slides_2_to_10_rendered_consistently() -> None:
    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    for count in (2, 5, 10):
        mutated_backlog = copy.deepcopy(backlog)
        mutated_backlog[0]["carousel"]["slides"] = [
            {
                "numero": i,
                "encabezado": f"Lámina {i}",
                "cuerpo": f"Contenido práctico {i} de spinning presencial.",
                "visual_nota": f"Foto estudio {i}",
            }
            for i in range(1, count + 1)
        ]
        mutated_backlog[0]["carousel"]["total_slides"] = count

        res_tpl = check_templates(PROJECT_ROOT / "templates", cfg, mutated_backlog, PROJECT_ROOT / "data")
        assert res_tpl.passed, res_tpl.details

        task = ScheduledTask(
            idempotency_key="2026-11-23:ig:feed_principal",
            run_date="2026-11-23",
            channel="ig",
            slot="feed_principal",
            template_name="instagram/carousel_slides.md",
            topic_id=mutated_backlog[0]["id"],
            linked_wp_topic_id=None,
            requires_human_checkpoint=True,
            checkpoint_note="",
        )
        deliv = generate_deliverable(task, mutated_backlog[0], cfg, PROJECT_ROOT / "templates")
        assert len(deliv.api_payload["children"]) == count
        assert f"Slide {count} — Lámina {count}" in deliv.preview_markdown


# ---------------------------------------------------------------------------
# F1, F13 & F12 — CLI --live pre-flight, estado incremental y errores limpios
# ---------------------------------------------------------------------------


def test_t5_cli_live_preflight_prevents_partial_http_when_meta_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _live_env(
        monkeypatch,
        META_IG_USER_ID="CHANGE_ME_ig_user_id",
        META_ACCESS_TOKEN="CHANGE_ME_meta_token",
    )
    http_calls: list[str] = []

    def _forbid_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeResponse:
        http_calls.append(req.full_url)
        return _FakeResponse({"id": 1})

    monkeypatch.setattr(urllib.request, "urlopen", _forbid_urlopen)

    out_dir = tmp_path / "out_preflight"
    state_file = tmp_path / "state_preflight.json"
    rc = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "all",
            "--live",
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
            "--config-dir",
            str(PROJECT_ROOT / "config"),
            "--data-dir",
            str(PROJECT_ROOT / "data"),
            "--templates-dir",
            str(PROJECT_ROOT / "templates"),
        ]
    )
    assert rc == 1
    assert http_calls == []
    assert not state_file.exists()


def test_t5_cli_live_incremental_state_survives_mid_loop_publish_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _live_env(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda _s: None)

    wp_posts: list[str] = []
    fail_ig = {"active": True}

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeResponse:
        url = req.full_url
        if "wp-json/wp/v2/posts" in url:
            wp_posts.append(url)
            return _FakeResponse({"id": 700 + len(wp_posts), "status": "draft"})
        if "graph.facebook.com" in url:
            if fail_ig["active"] and "/media" in url:
                raise urllib.error.HTTPError(url, 400, "Bad Request", None, io.BytesIO(b"{}"))
            if url.endswith("/media"):
                return _FakeResponse({"id": "CID_OK_1"})
            if "fields=status_code" in url:
                return _FakeResponse({"id": "CID_OK_1", "status_code": "FINISHED"})
            if url.endswith("/media_publish"):
                return _FakeResponse({"id": "PUB_IG_1"})
            if url.endswith("/feed"):
                return _FakeResponse({"id": "FB_OK_1"})
        raise AssertionError(f"Unexpected call: {url}")

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    out_dir = tmp_path / "out_mid"
    state_file = tmp_path / "state_mid.json"
    args = [
        "run-cycle",
        "--date",
        "2026-11-23",
        "--channel",
        "all",
        "--live",
        "--out-dir",
        str(out_dir),
        "--state-file",
        str(state_file),
        "--config-dir",
        str(PROJECT_ROOT / "config"),
        "--data-dir",
        str(PROJECT_ROOT / "data"),
        "--templates-dir",
        str(PROJECT_ROOT / "templates"),
    ]
    rc1 = cli_main(args)
    assert rc1 == 1
    assert len(wp_posts) == 1
    assert state_file.exists()
    state_mid = load_state(state_file)
    assert "2026-11-23:wp:articulo_principal" in state_mid.executed_keys

    # Reintento tras corregir IG: WP no se vuelve a publicar
    fail_ig["active"] = False
    rc2 = cli_main(args)
    assert rc2 == 0
    assert len(wp_posts) == 1
    state_final = load_state(state_file)
    assert "2026-11-23:fb:publicacion_diaria" in state_final.executed_keys


def test_t5_cli_missing_topic_slug_exits_cleanly_and_edge_branches(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = _setup_staged_workspace(tmp_path)
    backlog_path = ws / "data" / "topic_backlog.json"
    raw = json.loads(backlog_path.read_text(encoding="utf-8-sig"))
    del raw["topics"][0]["slug"]
    backlog_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    rc_bad = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--out-dir",
            str(tmp_path / "o_bad"),
            "--state-file",
            str(tmp_path / "s_bad.json"),
            "--config-dir",
            str(ws / "config"),
            "--data-dir",
            str(ws / "data"),
            "--templates-dir",
            str(ws / "templates"),
        ]
    )
    err_txt = capsys.readouterr().err
    assert rc_bad == 1
    assert "Error:" in err_txt
    assert "Traceback" not in err_txt

    # --days 0 en simulate
    rc_days0 = cli_main(["simulate", "--days", "0", "--out-dir", str(tmp_path / "sim0")])
    assert rc_days0 == 1

    # simulate limpia simulation_state.json pre-existente y run-cycle --include-kpi en domingo
    sim_dir = tmp_path / "sim_clean"
    sim_dir.mkdir()
    (sim_dir / "simulation_state.json").write_text("{corrupt", encoding="utf-8")
    rc_sim = cli_main(
        [
            "simulate",
            "--start-date",
            "2026-11-29",
            "--days",
            "1",
            "--out-dir",
            str(sim_dir),
            "--config-dir",
            str(PROJECT_ROOT / "config"),
            "--data-dir",
            str(PROJECT_ROOT / "data"),
            "--templates-dir",
            str(PROJECT_ROOT / "templates"),
        ]
    )
    assert rc_sim == 0

    rc_kpi = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-29",
            "--include-kpi",
            "--dry-run",
            "--out-dir",
            str(tmp_path / "out_kpi"),
            "--state-file",
            str(tmp_path / "state_kpi.json"),
            "--config-dir",
            str(PROJECT_ROOT / "config"),
            "--data-dir",
            str(PROJECT_ROOT / "data"),
            "--templates-dir",
            str(PROJECT_ROOT / "templates"),
        ]
    )
    assert rc_kpi == 0
    assert (tmp_path / "out_kpi" / "2026-11-29" / "weekly_kpi_2026-11-29.md").is_file()

    # validate fallido retorna 1
    (ws / "pyproject.toml").write_text("[invalid", encoding="utf-8")
    rc_val = cli_main(["validate", "--workspace", str(ws), "--config-dir", str(ws / "config")])
    assert rc_val == 1


# ---------------------------------------------------------------------------
# F3, F4, F7, F8 & F12 — parse_dotenv, escáner de secretos y tipos de config
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_line",
    [
        "WP_APP_PASSWORD" + '="unclosed\n',
        "WP_APP_PASSWORD" + "='unclosed\n",
        "WP_APP_PASSWORD" + '="unclosed # comment\n',
        "WP_APP_PASSWORD" + '="abc\\"\n',
        "NO_EQUALS_SIGN\n",
        "=missing_key\n",
    ],
)
def test_t5_parse_dotenv_rejects_unclosed_quotes_and_malformed_lines(
    tmp_path: Path, bad_line: str
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(bad_line, encoding="utf-8")
    with pytest.raises(ConfigError):
        parse_dotenv(env_file)


def test_t5_parse_dotenv_supports_export_prefix(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("export WP_USERNAME=studio_bot\n", encoding="utf-8")
    assert parse_dotenv(env_file)["WP_USERNAME"] == "studio_bot"


def test_t5_secret_scanner_bypasses_and_config_secret_detection(tmp_path: Path) -> None:
    assert not is_placeholder_value("CHANGE_ME_123 real_secret")
    assert is_placeholder_value("CHANGE_ME_123")

    bypass_samples = {
        "lower.env": "wp_app_password" + "=RealSecretPassword123\n",
        "space_lead.env": "WP_APP_PASSWORD" + '="  real_secret_with_space"\n',
        "prefix_bypass.env": "WP_APP_PASSWORD" + '="CHANGE_ME_123 real_secret"\n',
        "wp_spaces.env": "WP_APP_PASSWORD" + '="abcd efgh ijkl mnop"\n',
        "escaped_q.env": "WP_APP_PASSWORD" + '="ab\\"RealSecret99"\n',
        "aws.md": "key: " + "AKIA" + "IOSFODNN7EXAMPLE\n",
        "gh_pat.md": "pat: " + "github_pat_" + "11AAAAAA01234567890123456789012345\n",
        "gho.md": "tok: " + "gho_" + "SyntheticOAuthToken1234567890\n",
        "bearer.txt": "Authorization: " + "bearer " + "SecretTokenValue123456\n",
    }
    for fname, body in bypass_samples.items():
        case_dir = tmp_path / fname.replace(".", "_")
        case_dir.mkdir()
        (case_dir / fname).write_text(body, encoding="utf-8")
        res = scan_workspace_secrets(case_dir, strict=True)
        assert not res.passed, f"Escáner dejó pasar secreto en {fname}: {body!r}"

    # Sin strict=True omite .env pero sí detecta archivos no-.env
    env_dir = tmp_path / "non_strict"
    env_dir.mkdir()
    (env_dir / ".env").write_text("WP_APP_PASSWORD" + "=realSecret12345\n", encoding="utf-8")
    assert scan_workspace_secrets(env_dir, strict=False).passed
    assert not scan_workspace_secrets(env_dir, strict=True).passed

    # load_config rechaza app_password literal en channels.example.json
    cfg_dir = tmp_path / "cfg_secret"
    shutil.copytree(PROJECT_ROOT / "config", cfg_dir)
    ch_path = cfg_dir / "channels.example.json"
    ch_data = json.loads(ch_path.read_text(encoding="utf-8-sig"))
    ch_data["wordpress"]["app_password"] = "RealPlaintextPassword123"
    ch_path.write_text(json.dumps(ch_data), encoding="utf-8")
    with pytest.raises(SecretInConfigError):
        load_config(cfg_dir)


def test_t5_config_loader_type_errors_and_legacy_shapes(tmp_path: Path) -> None:
    assert normalize_weekday(0) == 0
    with pytest.raises(ConfigError):
        normalize_weekday(True)  # type: ignore[arg-type]
    with pytest.raises(ConfigError):
        normalize_weekday(9)

    cfg_dir = tmp_path / "cfg_types"
    shutil.copytree(PROJECT_ROOT / "config", cfg_dir)

    # Forma legacy plana de studio (horario string + palabras_clave_dm lista)
    studio_path = cfg_dir / "studio.example.json"
    studio_orig = json.loads(studio_path.read_text(encoding="utf-8-sig"))
    studio_legacy = dict(studio_orig)
    studio_legacy.pop("horarios", None)
    studio_legacy["horario"] = "Lun-Dom 07:00-20:00"
    studio_legacy["palabras_clave_dm"] = ["PRUEBA", "BICI"]
    studio_path.write_text(json.dumps(studio_legacy), encoding="utf-8")
    cfg_ok = load_config(cfg_dir)
    assert "PRUEBA" in cfg_ok.studio.palabras_clave_dm
    assert cfg_ok.studio.horarios["resumen"] == "Lun-Dom 07:00-20:00"

    # Error de tipo en studio.capacidad_bicis
    bad_studio = dict(studio_orig)
    bad_studio["capacidad_bicis"] = "twenty"
    studio_path.write_text(json.dumps(bad_studio), encoding="utf-8")
    with pytest.raises(ConfigError, match="capacidad_bicis"):
        load_config(cfg_dir)
    studio_path.write_text(json.dumps(studio_orig), encoding="utf-8")

    # Error de tipo en channels.wordpress.category_ids
    ch_path = cfg_dir / "channels.example.json"
    ch_orig = json.loads(ch_path.read_text(encoding="utf-8-sig"))
    bad_ch = copy.deepcopy(ch_orig)
    bad_ch["wordpress"]["category_ids"] = {"principiantes_tecnica": "bad"}
    ch_path.write_text(json.dumps(bad_ch), encoding="utf-8")
    with pytest.raises(ConfigError, match="category_ids"):
        load_config(cfg_dir)


# ---------------------------------------------------------------------------
# F7, F8, F11 & F12 — Publishers: userinfo URL, redacción, HTML 200, reintentos
# ---------------------------------------------------------------------------


def test_t5_publishers_userinfo_guard_and_extended_redaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _live_env(
        monkeypatch,
        WP_BASE_URL="https://" + "botuser:SuperSecretBasicPw@" + "clubspinning.online",
    )
    cfg = load_config(PROJECT_ROOT / "config")
    deliv = _make_deliverable("wp", {"wp_base_url": "https://clubspinning.online", "status": "draft"})
    ctx = PublishContext(config=cfg, out_dir=tmp_path, run_date="2026-11-24", live=True)

    with pytest.raises(LiveGuardError) as exc_info:
        verify_live_guard(deliv, ctx)
    assert "SuperSecretBasicPw" not in str(exc_info.value)

    samples = [
        "Authorization: " + "bearer " + "SecretTokenValue123456",
        "Authorization: " + "basic " + "Y2x1YjpzZWNyZXQ=",
        "aws=" + "AKIA" + "IOSFODNN7EXAMPLE",
        "gh=" + "gho_" + "SyntheticOAuthToken1234567890",
        "pat=" + "github_pat_" + "11AAAAAA01234567890123456789012345",
        "https://" + "user:Pass123@" + "clubspinning.online/wp-json",
        "-----BEGIN " + "RSA PRIVATE KEY-----\nMIIEowIBAAK\n-----END " + "RSA PRIVATE KEY-----",
    ]
    for s in samples:
        red = redact_text(s)
        assert "***REDACTED***" in red
        assert "SecretTokenValue123456" not in red
        assert "IOSFODNN7EXAMPLE" not in red
        assert "Pass123" not in red
        assert "MIIEowIBAAK" not in red

    red_obj = redact_data({"nested": [{"auth": samples[0]}]})
    assert "SecretTokenValue123456" not in json.dumps(red_obj)


def test_t5_live_publisher_non_json_200_retries_and_ig_error_branches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _live_env(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    cfg = load_config(PROJECT_ROOT / "config")
    topic = load_backlog(PROJECT_ROOT / "data")[0]

    # Non-JSON 200 HTML (e.g. WAF block) -> PublishError
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=30: _FakeResponse("<html><body>ModSecurity Block</body></html>"),
    )
    pub = LivePublisher(max_status_polls=2, status_poll_interval=0.0)
    wp_task = ScheduledTask(
        idempotency_key="2026-11-24:wp:articulo_principal",
        run_date="2026-11-24",
        channel="wp",
        slot="articulo_principal",
        template_name="wordpress/post_infografia.md",
        topic_id=topic["id"],
        linked_wp_topic_id=topic["id"],
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    wp_deliv = generate_deliverable(wp_task, topic, cfg, PROJECT_ROOT / "templates")
    ctx = PublishContext(config=cfg, out_dir=tmp_path / "waf", run_date="2026-11-24", live=True)
    with pytest.raises(PublishError, match="no-JSON"):
        pub.publish(wp_deliv, ctx)

    # 429 Retry-After -> éxito en 3er intento
    attempts = {"n": 0}

    def _retry_429(req: urllib.request.Request, timeout: int = 30) -> _FakeResponse:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise urllib.error.HTTPError(
                req.full_url, 429, "Too Many Requests", {"Retry-After": "1"}, io.BytesIO(b"{}")  # type: ignore[arg-type]
            )
        return _FakeResponse({"id": 555, "status": "draft"})

    monkeypatch.setattr(urllib.request, "urlopen", _retry_429)
    res_retry = pub.publish(wp_deliv, ctx)
    assert res_retry.remote_id == "555"
    assert attempts["n"] == 3

    # URLError agotado -> PublishError
    def _url_err(req: urllib.request.Request, timeout: int = 30) -> _FakeResponse:
        raise urllib.error.URLError("DNS timeout")

    monkeypatch.setattr(urllib.request, "urlopen", _url_err)
    with pytest.raises(PublishError, match="red"):
        pub.publish(wp_deliv, ctx)

    # IG missing id en child / parent / single y status inesperado
    ig_task = ScheduledTask(
        idempotency_key="2026-11-23:ig:feed_principal",
        run_date="2026-11-23",
        channel="ig",
        slot="feed_principal",
        template_name="instagram/carousel_slides.md",
        topic_id=topic["id"],
        linked_wp_topic_id=None,
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    ig_deliv = generate_deliverable(ig_task, topic, cfg, PROJECT_ROOT / "templates")
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=30: _FakeResponse({}))
    with pytest.raises(PublishError, match="no devolvió 'id'"):
        pub.publish(ig_deliv, ctx)

    # DryRunPublisher placeholder IDs cuando no están configurados en env
    monkeypatch.setenv("META_IG_USER_ID", "CHANGE_ME_ig")
    monkeypatch.setenv("META_PAGE_ID", "CHANGE_ME_fb")
    cfg_ph = load_config(PROJECT_ROOT / "config")
    dry_ig = DryRunPublisher().publish(
        ig_deliv, PublishContext(config=cfg_ph, out_dir=tmp_path / "dry_ph", run_date="2026-11-23", live=False)
    )
    assert any("CHANGE_ME_IG_USER_ID" in r["url"] for r in dry_ig.simulated_requests)


# ---------------------------------------------------------------------------
# F8 & F12 — kpi_reporter, cadence_engine y validators
# ---------------------------------------------------------------------------


def test_t5_kpi_reporter_rejects_nan_inf_bad_sections_and_triggers_recommendations(
    tmp_path: Path,
) -> None:
    base_metrics = json.loads((PROJECT_ROOT / "data" / "sample_metrics.json").read_text(encoding="utf-8-sig"))

    bad_cases = [
        {**base_metrics, "facebook": "bad"},
        {**base_metrics, "instagram": {**base_metrics["instagram"], "mensajes_dm_palabra_clave": ["PRUEBA"]}},
        {**base_metrics, "instagram": {**base_metrics["instagram"], "alcance_total": float("nan")}},
        {**base_metrics, "instagram": {**base_metrics["instagram"], "alcance_total": float("inf")}},
        {"totals": "bad"},
    ]
    for idx, bad in enumerate(bad_cases):
        if any(
            isinstance(v, float) and not math.isfinite(v)
            for v in (bad.get("instagram") or {}).values()
            if isinstance(v, (int, float))
        ):
            with pytest.raises(MetricsError):
                compute_kpi_summary(bad, date(2026, 11, 29))
        else:
            p = tmp_path / f"m_{idx}.json"
            p.write_text(json.dumps(bad), encoding="utf-8")
            with pytest.raises(MetricsError):
                loaded = load_metrics(p)
                compute_kpi_summary(loaded, date(2026, 11, 29))

    # Todas las 6 recomendaciones disparadas por métricas bajas
    low_flat = {
        "period": "2026-11-16 a 2026-11-22",
        "reach": 1000,
        "sends": 5,
        "saves": 5,
        "dm_trial_inquiries": 2,
        "booked_first_rides": 2,
        "attended_first_rides": 1,
        "wp_articles_published": 1,
        "wp_organic_sessions": 100,
        "wp_whatsapp_or_booking_clicks": 1,
    }
    low_sum = compute_kpi_summary(low_flat, date(2026, 11, 29))
    assert len(low_sum.recommendations) == 6

    # Todas las metas superadas -> recomendación de escalar
    high_sum = compute_kpi_summary(base_metrics, date(2026, 11, 29))
    assert len(high_sum.recommendations) == 1
    assert "superadas" in high_sum.recommendations[0].lower()


def test_t5_cadence_engine_and_validators_edge_branches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # atomic_write_text reintenta PermissionError y limpia .tmp al agotar
    target = tmp_path / "state.json"
    calls = {"n": 0}

    def _always_perm(_src: object, _dst: object) -> None:
        calls["n"] += 1
        raise PermissionError("OneDrive lock")

    monkeypatch.setattr(os, "replace", _always_perm)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    with pytest.raises(PermissionError):
        atomic_write_text(target, "{}")
    assert calls["n"] == 3
    assert not [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]
    monkeypatch.undo()

    # load_state rechaza JSON no-dict
    bad_state = tmp_path / "bad_state.json"
    bad_state.write_text("[]", encoding="utf-8")
    with pytest.raises(StateError):
        load_state(bad_state)

    # is_wp_due con wp_enabled=False y target_days vacío
    cfg = load_config(PROJECT_ROOT / "config")
    cad_disabled = copy.copy(cfg.cadence)
    object.__setattr__(cad_disabled, "wp_enabled", False)
    assert not is_wp_due(date(2026, 11, 24), None, cad_disabled)

    cad_any_day = copy.copy(cfg.cadence)
    object.__setattr__(cad_any_day, "wp_target_days_of_week", ())
    assert is_wp_due(date(2026, 11, 26), "2026-11-24", cad_any_day)

    with pytest.raises(StateError):
        select_topic([], [])

    # compute_due_tasks sin human_checkpoints y con slot sin days_of_week
    cad_min = copy.copy(cfg.cadence)
    object.__setattr__(cad_min, "human_checkpoints", [])
    object.__setattr__(
        cad_min,
        "ig_daily_slots",
        {"always": {"template": "instagram/caption_local.md"}, "mon_only": {"days_of_week": ["monday"], "template": "instagram/caption_local.md"}},
    )
    backlog = load_backlog(PROJECT_ROOT / "data")
    tasks_tue = compute_due_tasks(date(2026, 11, 24), CadenceState(), cad_min, backlog, channel_filter="ig")
    assert [t.slot for t in tasks_tue] == ["always"]

    # validators: check_data_files con carousel="invalid" y <10 temas
    bad_data_dir = tmp_path / "bad_data"
    shutil.copytree(PROJECT_ROOT / "data", bad_data_dir)
    tb_path = bad_data_dir / "topic_backlog.json"
    tb = json.loads(tb_path.read_text(encoding="utf-8-sig"))
    tb["topics"][0]["carousel"] = "invalid"
    tb_path.write_text(json.dumps(tb), encoding="utf-8")
    res_car = check_data_files(bad_data_dir)
    assert not res_car[0].passed
    assert "carousel" in res_car[0].details

    # validators: check_python_syntax_and_stdlib error de sintaxis y from-import prohibido
    bad_ws = tmp_path / "bad_ws"
    (bad_ws / "automation").mkdir(parents=True)
    (bad_ws / "automation" / "broken.py").write_text("def bad(:\n", encoding="utf-8")
    (bad_ws / "automation" / "ext.py").write_text("from requests import get\n", encoding="utf-8")
    res_py = check_python_syntax_and_stdlib(bad_ws)
    assert not res_py.passed
    assert "sintaxis" in res_py.details and "requests" in res_py.details

    # validators: check_toml_and_configs dependencies no vacío
    (bad_ws / "pyproject.toml").write_text('[project]\nname = "x"\ndependencies = ["requests"]\n', encoding="utf-8")
    res_toml, _ = check_toml_and_configs(bad_ws, PROJECT_ROOT / "config")
    assert not res_toml.passed
    assert "dependencies" in res_toml.details


# ---------------------------------------------------------------------------
# Tier 5 Iteración 2 (G1–G7) — Regresiones específicas
# ---------------------------------------------------------------------------


def test_t5_r2_g1_secret_scanner_unquoted_spaces_json_escaped_quotes_and_env_suffix(
    tmp_path: Path,
) -> None:
    assert not is_placeholder_value('CHANGE_ME"real_secret')
    assert not is_placeholder_value('CHANGE_ME\\"real_secret')
    assert is_placeholder_value("CHANGE_ME_123")

    # 1. Unquoted .env con espacio después del prefijo CHANGE_ME_
    d_space = tmp_path / "env_space"
    d_space.mkdir()
    (d_space / ".env").write_text(
        "WP_APP_PASSWORD" + "=CHANGE_ME_123 real_secret_after_space\n", encoding="utf-8"
    )
    res_space = scan_workspace_secrets(d_space, strict=True)
    assert not res_space.passed

    # 2. Unquoted .env con comentario inline # tras placeholder sigue permitido
    d_comment = tmp_path / "env_comment"
    d_comment.mkdir()
    (d_comment / ".env").write_text(
        "WP_APP_PASSWORD" + "=CHANGE_ME_123 # comentario seguro\n", encoding="utf-8"
    )
    assert scan_workspace_secrets(d_comment, strict=True).passed

    # 3. JSON con comilla escapada tras prefijo CHANGE_ME
    d_json = tmp_path / "json_escaped"
    d_json.mkdir()
    (d_json / "extra.json").write_text(
        '{"wp_app_password"' + ': "CHANGE_ME\\"real_secret"}\n', encoding="utf-8"
    )
    res_json = scan_workspace_secrets(d_json, strict=True)
    assert not res_json.passed

    # 4. Clave JSON terminada en _ENV en mayúsculas sigue permitida como puntero
    d_env_ptr = tmp_path / "json_env_ptr"
    d_env_ptr.mkdir()
    (d_env_ptr / "channels.json").write_text(
        '{"WP_PASSWORD_ENV": "WP_APP_PASSWORD"}\n', encoding="utf-8"
    )
    assert scan_workspace_secrets(d_env_ptr, strict=True).passed


def test_t5_r2_g2_emphasis_html_triple_and_mixed_nested_stars() -> None:
    assert markdown_to_basic_html("**bold *italic***") == "<p><strong>bold <em>italic</em></strong></p>"
    assert markdown_to_basic_html("***both***") == "<p><strong><em>both</em></strong></p>"
    assert markdown_to_basic_html("***italic* bold**") == "<p><strong><em>italic</em> bold</strong></p>"
    assert markdown_to_basic_html("***bold** italic*") == "<p><em><strong>bold</strong> italic</em></p>"
    assert markdown_to_basic_html("*italic **bold***") == "<p><em>italic <strong>bold</strong></em></p>"
    assert markdown_to_basic_html("**a***") == "<p><strong>a</strong>*</p>"
    assert markdown_to_basic_html("***a**") == "<p>*<strong>a</strong></p>"
    assert markdown_to_basic_html("2 * 3 = 6 y 4 * 5 = 20") == "<p>2 * 3 = 6 y 4 * 5 = 20</p>"


def test_t5_r2_g3_g4_validators_non_table_project_and_template_errors_no_crash(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # G3: project = "not-a-table" y dependencies no-lista no lanzan AttributeError
    for sub in ("g3", "g4a", "g4b"):
        (tmp_path / sub).mkdir()
    ws_g3 = _setup_staged_workspace(tmp_path / "g3")
    (ws_g3 / "pyproject.toml").write_text('project = "not-a-table"\n', encoding="utf-8")
    chk_g3, _ = check_toml_and_configs(ws_g3, ws_g3 / "config")
    assert not chk_g3.passed
    rep_g3 = validate_workspace(ws_g3, config_dir=ws_g3 / "config")
    assert not rep_g3.passed
    rc_g3 = cli_main(["validate", "--workspace", str(ws_g3), "--config-dir", str(ws_g3 / "config")])
    assert rc_g3 == 1
    assert "Traceback" not in capsys.readouterr().err

    (ws_g3 / "pyproject.toml").write_text('[project]\ndependencies = "requests"\n', encoding="utf-8")
    chk_deps, _ = check_toml_and_configs(ws_g3, ws_g3 / "config")
    assert not chk_deps.passed

    # G4a: MetricsError en sample_metrics.json no escapa de validate_workspace
    ws_g4a = _setup_staged_workspace(tmp_path / "g4a")
    m_path = ws_g4a / "data" / "sample_metrics.json"
    m_data = json.loads(m_path.read_text(encoding="utf-8-sig"))
    m_data["wordpress"]["articulos_publicados"] = "bad_str"
    m_path.write_text(json.dumps(m_data), encoding="utf-8")
    rep_g4a = validate_workspace(ws_g4a, config_dir=ws_g4a / "config")
    assert not rep_g4a.passed
    assert any("templates_hygiene" in err for err in rep_g4a.errors)

    # G4b: TemplateRenderError por estructura faltante en topic_backlog.json no escapa
    ws_g4b = _setup_staged_workspace(tmp_path / "g4b")
    tb_path = ws_g4b / "data" / "topic_backlog.json"
    tb_data = json.loads(tb_path.read_text(encoding="utf-8-sig"))
    del tb_data["topics"][0]["secciones"][0]["subtitulo"]
    tb_path.write_text(json.dumps(tb_data), encoding="utf-8")
    rep_g4b = validate_workspace(ws_g4b, config_dir=ws_g4b / "config")
    assert not rep_g4b.passed
    assert any("templates_hygiene" in err for err in rep_g4b.errors)


@pytest.mark.parametrize("non_dict_body", ["[]", "null", '"ok"', "123"])
def test_t5_r2_g5_live_publisher_rejects_non_dict_json_responses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, non_dict_body: str
) -> None:
    _live_env(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    cfg = load_config(PROJECT_ROOT / "config")
    topic = load_backlog(PROJECT_ROOT / "data")[0]
    wp_task = ScheduledTask(
        idempotency_key="2026-11-24:wp:articulo_principal",
        run_date="2026-11-24",
        channel="wp",
        slot="articulo_principal",
        template_name="wordpress/post_infografia.md",
        topic_id=topic["id"],
        linked_wp_topic_id=topic["id"],
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    wp_deliv = generate_deliverable(wp_task, topic, cfg, PROJECT_ROOT / "templates")
    ctx = PublishContext(config=cfg, out_dir=tmp_path / "non_dict", run_date="2026-11-24", live=True)

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=30: _FakeResponse(non_dict_body),
    )
    with pytest.raises(PublishError, match="se esperaba objeto"):
        LivePublisher(max_status_polls=1, status_poll_interval=0.0).publish(wp_deliv, ctx)


def test_t5_r2_g6_load_state_rejects_non_string_dates_and_cli_no_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for idx, bad_payload in enumerate(
        [
            {"last_wp_post_date": 12345},
            {"last_kpi_date": 999},
            {"last_wp_post_date": "not-a-date"},
            {"last_kpi_date": "2026-99-99"},
            {"schema_version": "bad"},
            {"schema_version": True},
        ]
    ):
        st_path = tmp_path / f"bad_state_{idx}.json"
        st_path.write_text(json.dumps(bad_payload), encoding="utf-8")
        with pytest.raises(StateError):
            load_state(st_path)

    cli_state = tmp_path / "cli_bad_state.json"
    cli_state.write_text('{"last_wp_post_date": 12345}', encoding="utf-8")
    rc = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--out-dir",
            str(tmp_path / "out_bad_state"),
            "--state-file",
            str(cli_state),
            "--config-dir",
            str(PROJECT_ROOT / "config"),
            "--data-dir",
            str(PROJECT_ROOT / "data"),
            "--templates-dir",
            str(PROJECT_ROOT / "templates"),
        ]
    )
    err = capsys.readouterr().err
    assert rc == 1
    assert "Error:" in err
    assert "Traceback" not in err


def test_t5_r2_g7_redact_text_and_scanner_handle_at_inside_url_password() -> None:
    redacted = redact_text("https://" + "user:p@ss@" + "clubspinning.online/wp-json")
    assert redacted == "***REDACTED***clubspinning.online/wp-json"
    assert "p@ss" not in redacted
    assert "ss@" not in redacted

    hits = scan_dict_for_embedded_secrets(
        {"url": "https://" + "user:CHANGE_ME@real@" + "clubspinning.online/wp-json"}
    )
    assert hits


# ---------------------------------------------------------------------------
# Tier 5 Iteración 3 (G1-R3-1, G1-R3-2, G3/G4-R3-3) — Regresiones específicas
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "suffix",
    [
        "#real_secret",
        "'real_secret",
        '"real_secret',
        ",real_secret",
        "}real_secret",
        "]real_secret",
    ],
)
def test_t5_r3_g1_dotenv_unquoted_delimiters_and_parse_dotenv_parity(
    tmp_path: Path, suffix: str
) -> None:
    env_dir = tmp_path / "case"
    env_dir.mkdir()
    env_path = env_dir / ".env"
    env_path.write_text("WP_APP_PASSWORD" + "=CHANGE_ME_123" + suffix + "\n", encoding="utf-8")

    parsed = parse_dotenv(env_path)
    assert parsed["WP_APP_PASSWORD"] == "CHANGE_ME_123" + suffix
    assert not is_placeholder_value(parsed["WP_APP_PASSWORD"])

    res = scan_workspace_secrets(env_dir, strict=True)
    assert not res.passed, f"Escáner omitió bypass .env con sufijo {suffix!r}"


def test_t5_r3_g1_dotenv_safe_comment_overwritten_key_and_malformed_local(tmp_path: Path) -> None:
    safe_dir = tmp_path / "safe"
    safe_dir.mkdir()
    (safe_dir / ".env").write_text("WP_APP_PASSWORD" + "=CHANGE_ME_123 # comentario seguro\n", encoding="utf-8")
    assert parse_dotenv(safe_dir / ".env")["WP_APP_PASSWORD"] == "CHANGE_ME_123"
    assert scan_workspace_secrets(safe_dir, strict=True).passed

    dup_dir = tmp_path / "dup"
    dup_dir.mkdir()
    (dup_dir / ".env").write_text(
        "WP_APP_PASSWORD" + "=RealLeakedFirstLine123\n" + "WP_APP_PASSWORD" + "=CHANGE_ME_123\n",
        encoding="utf-8",
    )
    assert not scan_workspace_secrets(dup_dir, strict=True).passed

    bad_local_dir = tmp_path / "bad_local"
    bad_local_dir.mkdir()
    (bad_local_dir / ".env.local").write_text("WP_APP_PASSWORD" + '="unclosed\n', encoding="utf-8")
    assert not scan_workspace_secrets(bad_local_dir, strict=True).passed


def test_t5_r3_g1_json_env_pointer_keys_require_env_var_name_or_placeholder(tmp_path: Path) -> None:
    for idx, bad_json in enumerate(
        [
            '{"wp_password_env"' + ': "super_secret_12345"}\n',
            '{"env_var"' + ': "super_secret_12345"}\n',
        ]
    ):
        d = tmp_path / f"bad_ptr_{idx}"
        d.mkdir()
        (d / "extra.json").write_text(bad_json, encoding="utf-8")
        res = scan_workspace_secrets(d, strict=True)
        assert not res.passed, f"Escáner permitió puntero env sospechoso: {bad_json!r}"

    safe_dir = tmp_path / "safe_ptr"
    safe_dir.mkdir()
    (safe_dir / "extra.json").write_text(
        '{"wp_password_env": "WP_APP_PASSWORD", "env_var": "META_ACCESS_TOKEN", "other_env": "CHANGE_ME_env"}\n',
        encoding="utf-8",
    )
    assert scan_workspace_secrets(safe_dir, strict=True).passed


def test_t5_r3_g3_g4_validate_workspace_handles_invalid_utf8_bytes_cleanly(tmp_path: Path) -> None:
    bad_bytes = b"\xff\xfe\x00\x00invalid_utf8"

    targets = [
        ("pyproject", Path("pyproject.toml"), False),
        ("template", Path("templates/wordpress/articulo_educativo.md"), False),
        ("metrics", Path("data/sample_metrics.json"), False),
        ("config", Path("config/studio.example.json"), False),
        ("dotenv", Path(".env"), True),
    ]
    for name, rel_path, strict in targets:
        case_root = tmp_path / name
        case_root.mkdir()
        ws = _setup_staged_workspace(case_root)
        (ws / rel_path).write_bytes(bad_bytes)
        report = validate_workspace(ws, config_dir=ws / "config", strict_secrets=strict)
        assert not report.passed, f"validate_workspace debió fallar con UTF-8 inválido en {rel_path}"
        assert report.errors


# ---------------------------------------------------------------------------
# Tier 5 Iteración 6 (G1-R5-1, G2-R5-1, G3-R5-1) — Regresiones específicas
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_id",
    [
        "../../pwned_outside_outbox",
        "guia:spinning",
        "a/b",
        "a\\b",
        ".hidden",
        "slug.",
        "slug ",
        " slug",
        "a*b",
        "a?b",
        'a"b',
        "a<b",
        "a>b",
        "a|b",
        "bad\x00slug",
        "CON",
        "prn",
        "AUX",
        "nul",
        "COM1",
        "lpt9",
        "",
    ],
)
def test_t5_r5_g1_is_safe_identifier_rejects_traversal_and_windows_reserved(bad_id: str) -> None:
    assert not is_safe_identifier(bad_id)


def test_t5_r5_g1_slug_slot_defense_in_depth_and_publishers_containment(tmp_path: Path) -> None:
    for ok_id in ("ajuste-bici-primera-clase-spinning", "articulo_principal", "test-slug", "slot_1"):
        assert is_safe_identifier(ok_id)

    # 1. Backlog con traversal y caracteres inválidos en Windows rechazado en load_backlog y check_data_files
    for idx, bad_slug in enumerate(("../../pwned_outside_outbox", "guia:spinning", "CON")):
        case_root = tmp_path / f"case_{idx}"
        case_root.mkdir()
        ws = _setup_staged_workspace(case_root)
        tb_path = ws / "data" / "topic_backlog.json"
        tb = json.loads(tb_path.read_text(encoding="utf-8-sig"))
        tb["topics"][0]["slug"] = bad_slug
        tb_path.write_text(json.dumps(tb, ensure_ascii=False), encoding="utf-8")

        with pytest.raises(TemplateRenderError, match="slug"):
            load_backlog(ws / "data")

        chk_data, _ = check_data_files(ws / "data")
        assert not chk_data.passed

        rep = validate_workspace(ws, config_dir=ws / "config", strict_secrets=True)
        assert not rep.passed

        nested_out = ws / "nested" / "outbox"
        rc = cli_main(
            [
                "run-cycle",
                "--date",
                "2026-11-24",
                "--out-dir",
                str(nested_out),
                "--state-file",
                str(ws / "state.json"),
                "--config-dir",
                str(ws / "config"),
                "--data-dir",
                str(ws / "data"),
                "--templates-dir",
                str(ws / "templates"),
            ]
        )
        assert rc == 1
        assert not (ws / "nested" / "pwned_outside_outbox.html").exists()
        assert not (ws / "nested" / "pwned_outside_outbox_infografia.svg").exists()

    # 2. Slots inválidos en cadence.json rechazados por load_config
    cfg_dir = tmp_path / "cfg_bad_slot"
    shutil.copytree(PROJECT_ROOT / "config", cfg_dir)
    cad_path = cfg_dir / "cadence.json"
    cad_orig = json.loads(cad_path.read_text(encoding="utf-8-sig"))

    bad_wp = copy.deepcopy(cad_orig)
    bad_wp["wordpress"]["slot"] = "../escape"
    cad_path.write_text(json.dumps(bad_wp), encoding="utf-8")
    with pytest.raises(ConfigError, match="slot"):
        load_config(cfg_dir)

    bad_ig = copy.deepcopy(cad_orig)
    bad_ig["instagram"]["daily_slots"]["bad:slot"] = bad_ig["instagram"]["daily_slots"].pop("stories_diarias")
    cad_path.write_text(json.dumps(bad_ig), encoding="utf-8")
    with pytest.raises(ConfigError, match="slot"):
        load_config(cfg_dir)

    # 3. _write_artifacts_and_audit y _safe_filename rechazan o neutralizan traversal directo
    cfg = load_config(PROJECT_ROOT / "config")
    crafted = Deliverable(
        task=ScheduledTask(
            idempotency_key="2026-11-24:wp:articulo_principal",
            run_date="2026-11-24",
            channel="wp",
            slot="articulo_principal",
            template_name="wordpress/post_infografia.md",
            topic_id="spin-001",
            linked_wp_topic_id="spin-001",
            requires_human_checkpoint=True,
            checkpoint_note="",
        ),
        channel="wp",
        slot="articulo_principal",
        title="Test",
        slug="../../pwned_outside_outbox",
        preview_markdown="# Test",
        html_body="<h1>Test</h1>",
        svg_infographic="<svg/>",
        api_payload={},
    )
    pub_out = tmp_path / "pub_nested" / "outbox"
    with pytest.raises(ValueError, match="inseguro"):
        _write_artifacts_and_audit(
            crafted,
            PublishContext(config=cfg, out_dir=pub_out, run_date="2026-11-24"),
            mode="dry_run",
            remote_id="dry-1",
            requests_spec=[],
        )
    assert not (tmp_path / "pub_nested" / "pwned_outside_outbox.html").exists()
    assert _safe_filename("../CON") not in {"../CON", "CON"}
    assert ".." not in _safe_filename("../../etc/passwd")


def test_t5_r5_g2_secret_scanner_shadowed_hash_yaml_and_inline_assignments(tmp_path: Path) -> None:
    # 1. Shadowed .env line-1 #secret followed by placeholder on line 2
    d_dup = tmp_path / "dup_hash_env"
    d_dup.mkdir()
    (d_dup / ".env").write_text(
        "WP_APP_PASSWORD" + "=CHANGE_ME_123#RealLeakedSecretOnLine1\n" + "WP_APP_PASSWORD" + "=CHANGE_ME_123\n",
        encoding="utf-8",
    )
    res_dup = scan_workspace_secrets(d_dup, strict=True)
    assert not res_dup.passed

    # 2. Non-.env YAML #secret without leading space
    d_yml = tmp_path / "yml_hash"
    d_yml.mkdir()
    (d_yml / "secrets.yml").write_text(
        "WP_APP_PASSWORD" + ": CHANGE_ME_123#real_secret\n",
        encoding="utf-8",
    )
    res_yml = scan_workspace_secrets(d_yml, strict=True)
    assert not res_yml.passed

    # 3. Inline mid-line secret assignment in markdown/text/yaml
    d_inline = tmp_path / "inline_md"
    d_inline.mkdir()
    (d_inline / "notes.md").write_text(
        "Run: curl -d " + "WP_APP_PASSWORD" + "=RealSecretPassword999 https://x\n",
        encoding="utf-8",
    )
    res_inline = scan_workspace_secrets(d_inline, strict=True)
    assert not res_inline.passed

    # 4. Safe comments, boolean/null literals, and env pointers remain allowed
    d_safe = tmp_path / "safe_all"
    d_safe.mkdir()
    (d_safe / ".env").write_text("WP_APP_PASSWORD" + "=CHANGE_ME_123 # comentario seguro\n", encoding="utf-8")
    (d_safe / "secrets.yml").write_text("WP_APP_PASSWORD" + ": CHANGE_ME_123 # comentario yaml\n", encoding="utf-8")
    (d_safe / "cfg.json").write_text(
        json.dumps(
            {
                "requires_page_access_token": True,
                "optional_token": None,
                "password_env": "WP_APP_PASSWORD",
                "meta_access_token_env": "META_ACCESS_TOKEN",
            }
        ),
        encoding="utf-8",
    )
    res_safe = scan_workspace_secrets(d_safe, strict=True)
    assert res_safe.passed, res_safe.details

    # 5. Clean repository still passes strict scan with 0 false positives
    repo_res = scan_workspace_secrets(PROJECT_ROOT, strict=True)
    assert repo_res.passed, repo_res.details


def test_t5_r5_g3_config_loader_validates_hhmm_bounds_and_https_urls(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "cfg_g3"
    shutil.copytree(PROJECT_ROOT / "config", cfg_dir)

    cad_path = cfg_dir / "cadence.json"
    cad_orig = json.loads(cad_path.read_text(encoding="utf-8-sig"))

    # Valid boundary hours 00:00 and 23:59 pass
    cad_ok = copy.deepcopy(cad_orig)
    cad_ok["wordpress"]["publish_hour_local"] = "00:00"
    cad_ok["weekly_kpi"]["run_hour_local"] = "23:59"
    cad_path.write_text(json.dumps(cad_ok), encoding="utf-8")
    assert load_config(cfg_dir).cadence.wp_publish_hour_local == "00:00"

    # Invalid HH:MM formats/bounds fail in load_config
    for bad_hour in ("99:99", "24:00", "12:60", "7:30", "invalid", ""):
        bad_cad = copy.deepcopy(cad_orig)
        bad_cad["wordpress"]["publish_hour_local"] = bad_hour
        cad_path.write_text(json.dumps(bad_cad), encoding="utf-8")
        with pytest.raises(ConfigError, match="HH:MM|fuera de rango"):
            load_config(cfg_dir)

    bad_kpi_cad = copy.deepcopy(cad_orig)
    bad_kpi_cad["weekly_kpi"]["run_hour_local"] = "25:10"
    cad_path.write_text(json.dumps(bad_kpi_cad), encoding="utf-8")
    with pytest.raises(ConfigError, match="HH:MM|fuera de rango"):
        load_config(cfg_dir)
    cad_path.write_text(json.dumps(cad_orig), encoding="utf-8")

    # Non-HTTPS public_media_base_url fails in load_config
    ch_path = cfg_dir / "channels.example.json"
    ch_orig = json.loads(ch_path.read_text(encoding="utf-8-sig"))
    bad_ch = copy.deepcopy(ch_orig)
    bad_ch["wordpress"]["public_media_base_url"] = "http://clubspinning.online/wp-content/uploads"
    ch_path.write_text(json.dumps(bad_ch), encoding="utf-8")
    with pytest.raises(ConfigError, match="HTTPS"):
        load_config(cfg_dir)
    ch_path.write_text(json.dumps(ch_orig), encoding="utf-8")

    # Non-HTTPS studio URLs (url_horarios, url_blog, whatsapp_url_base) fail in load_config
    st_path = cfg_dir / "studio.example.json"
    st_orig = json.loads(st_path.read_text(encoding="utf-8-sig"))
    for url_field in ("url_horarios", "url_blog", "whatsapp_url_base"):
        bad_st = copy.deepcopy(st_orig)
        bad_st[url_field] = "http://clubspinning.online/test"
        st_path.write_text(json.dumps(bad_st), encoding="utf-8")
        with pytest.raises(ConfigError, match="HTTPS"):
            load_config(cfg_dir)
