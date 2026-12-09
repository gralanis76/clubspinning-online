"""Pruebas de resiliencia Meta (Instagram Reels polling/retries, aislamiento por canal, FB token/URLs y verificación media)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import urllib.error
import urllib.request

import pytest

from automation.cadence_engine import ScheduledTask, load_state
from automation.cli import _check_public_media_url, main as cli_main
from automation.config_loader import load_config
from automation.content_generator import generate_deliverable, load_backlog
from automation.publishers import LivePublisher, PublishContext, PublishError


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class _FakeHTTPResp:
    def __init__(self, payload: dict[str, object], *, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self._raw = json.dumps(payload).encode("utf-8")
        self.status = status
        self.headers = headers or {"Content-Type": "application/json"}

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _FakeHTTPResp:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None


def _setup_live_env(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> dict[str, str]:
    values = {
        "ALLOW_LIVE_PUBLISH": "true",
        "AUTO_GENERATE_REELS": "false",
        "SKIP_UNPUBLISHED_REELS": "false",
        "WP_BASE_URL": "https://clubspinning.online",
        "WP_USERNAME": "club_bot",
        "WP_APP_PASSWORD": "synthetic_wp_app_password_secret",
        "WP_DEFAULT_STATUS": "draft",
        "META_IG_USER_ID": "17841499887766",
        "META_PAGE_ID": "100000000000123",
        "META_ACCESS_TOKEN": "EAA" + "SyntheticLiveTokenValue1234567890",
        "META_PAGE_ACCESS_TOKEN": "",
    }
    values.update(overrides)
    for k, v in values.items():
        monkeypatch.setenv(k, v)
    return values


def _make_reel_deliverable(cfg: object) -> object:
    backlog = load_backlog(PROJECT_ROOT / "data")
    topic = backlog[0]
    task = ScheduledTask(
        idempotency_key="2026-12-08:ig:feed_principal",
        run_date="2026-12-08",
        channel="ig",
        slot="feed_principal",
        template_name="instagram/reel_script.md",
        topic_id=topic["id"],
        linked_wp_topic_id=None,
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    return generate_deliverable(task, topic, cfg, PROJECT_ROOT / "templates")


def test_ig_reel_default_polling_waits_beyond_5_polls_for_video_transcoding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_live_env(monkeypatch)
    sleeps: list[float] = []
    monkeypatch.setattr("time.sleep", lambda s: sleeps.append(float(s)))

    cfg = load_config(PROJECT_ROOT / "config")
    deliverable = _make_reel_deliverable(cfg)
    ctx = PublishContext(config=cfg, out_dir=tmp_path / "out", run_date="2026-12-08", live=True)

    polls = {"n": 0}

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResp:
        if req.full_url.endswith("/media"):
            return _FakeHTTPResp({"id": "REEL_SLOW_TRANSCODE"})
        if "fields=status_code" in req.full_url:
            polls["n"] += 1
            # Simula 10 sondeos IN_PROGRESS (~50s reales) antes de FINISHED
            status = "IN_PROGRESS" if polls["n"] <= 10 else "FINISHED"
            return _FakeHTTPResp({"id": "REEL_SLOW_TRANSCODE", "status_code": status})
        if req.full_url.endswith("/media_publish"):
            return _FakeHTTPResp({"id": "PUBLISHED_REEL_SLOW"})
        raise AssertionError(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    res = LivePublisher().publish(deliverable, ctx)
    assert res.remote_id == "PUBLISHED_REEL_SLOW"
    assert polls["n"] == 11
    assert len(sleeps) == 10
    assert all(s == 5.0 for s in sleeps)


def test_ig_media_publish_retries_on_transient_not_ready_2207027(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_live_env(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda _s: None)

    cfg = load_config(PROJECT_ROOT / "config")
    deliverable = _make_reel_deliverable(cfg)
    ctx = PublishContext(config=cfg, out_dir=tmp_path / "out", run_date="2026-12-08", live=True)

    pub_attempts = {"n": 0}

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResp:
        if req.full_url.endswith("/media"):
            return _FakeHTTPResp({"id": "REEL_TRANSIENT"})
        if "fields=status_code" in req.full_url:
            return _FakeHTTPResp({"id": "REEL_TRANSIENT", "status_code": "FINISHED"})
        if req.full_url.endswith("/media_publish"):
            pub_attempts["n"] += 1
            if pub_attempts["n"] == 1:
                err_body = json.dumps(
                    {
                        "error": {
                            "message": "Media ID is not available",
                            "code": 9007,
                            "error_subcode": 2207027,
                        }
                    }
                ).encode("utf-8")
                raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(err_body))
            return _FakeHTTPResp({"id": "PUBLISHED_AFTER_RETRY"})
        raise AssertionError(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    res = LivePublisher().publish(deliverable, ctx)
    assert res.remote_id == "PUBLISHED_AFTER_RETRY"
    assert pub_attempts["n"] == 2


def test_ig_container_error_fetches_detailed_status_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_live_env(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda _s: None)

    cfg = load_config(PROJECT_ROOT / "config")
    deliverable = _make_reel_deliverable(cfg)
    ctx = PublishContext(config=cfg, out_dir=tmp_path / "out", run_date="2026-12-08", live=True)

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResp:
        if req.full_url.endswith("/media"):
            return _FakeHTTPResp({"id": "REEL_ERR_DETAIL"})
        if "fields=status_code,status" in req.full_url:
            return _FakeHTTPResp(
                {
                    "id": "REEL_ERR_DETAIL",
                    "status_code": "ERROR",
                    "status": "Error: Video codec not supported",
                }
            )
        if "fields=status_code" in req.full_url:
            return _FakeHTTPResp({"id": "REEL_ERR_DETAIL", "status_code": "ERROR"})
        raise AssertionError(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    with pytest.raises(PublishError, match="Video codec not supported"):
        LivePublisher().publish(deliverable, ctx)


def test_fb_page_token_fallback_on_401_and_redacts_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_live_env(monkeypatch)
    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    task = ScheduledTask(
        idempotency_key="2026-12-08:fb:publicacion_diaria",
        run_date="2026-12-08",
        channel="fb",
        slot="publicacion_diaria",
        template_name="facebook/post_comunidad_local.md",
        topic_id=backlog[0]["id"],
        linked_wp_topic_id=None,
        requires_human_checkpoint=False,
        checkpoint_note="",
    )
    deliverable = generate_deliverable(task, backlog[0], cfg, PROJECT_ROOT / "templates")
    ctx = PublishContext(config=cfg, out_dir=tmp_path / "out", run_date="2026-12-08", live=True)

    resolved_secret = "EAA_RESOLVED_PAGE_SECRET_9999"

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResp:
        auth = req.get_header("Authorization") or ""
        if req.get_method() == "POST" and req.full_url.endswith("/feed"):
            if resolved_secret not in auth:
                raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":{"code":190}}'))
            return _FakeHTTPResp({"id": "100000000000123_555"})
        if req.get_method() == "GET" and "fields=access_token" in req.full_url:
            return _FakeHTTPResp({"access_token": resolved_secret})
        raise AssertionError(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    res = LivePublisher().publish(deliverable, ctx)
    assert res.remote_id == "100000000000123_555"
    assert resolved_secret not in json.dumps(res.simulated_requests)


def test_run_cycle_live_isolates_ig_failure_so_facebook_still_publishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _setup_live_env(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda _s: None)

    fb_published: list[str] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResp:
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        if req.full_url.endswith("/media"):
            if body and body.get("media_type") == "STORIES":
                return _FakeHTTPResp({"id": "STORY_OK_1"})
            if body and body.get("media_type") == "REELS":
                return _FakeHTTPResp({"id": "REEL_BROKEN_1"})
        if "fields=status_code" in req.full_url:
            if "STORY_OK_1" in req.full_url:
                return _FakeHTTPResp({"id": "STORY_OK_1", "status_code": "FINISHED"})
            return _FakeHTTPResp({"id": "REEL_BROKEN_1", "status_code": "ERROR", "status": "Error: test reel fail"})
        if req.full_url.endswith("/media_publish"):
            return _FakeHTTPResp({"id": "PUB_STORY_OK_1"})
        if req.full_url.endswith("/feed"):
            fb_published.append(req.full_url)
            return _FakeHTTPResp({"id": "100000000000123_FB_OK"})
        raise AssertionError(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    out_dir = tmp_path / "out"
    state_file = tmp_path / "state.json"
    # 2026-12-08 es martes (sin WP; tiene IG stories, IG Reel, FB)
    # Pre-poblar last_wp_post_date=2026-12-07 para que no intente WP en martes
    state_file.write_text(
        json.dumps({"schema_version": 1, "last_wp_post_date": "2026-12-07", "executed_keys": {}, "used_topics_by_channel": {}}),
        encoding="utf-8",
    )

    rc = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-12-08",
            "--web-target",
            "pages",
            "--site-dir",
            str(tmp_path / "site"),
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
    captured = capsys.readouterr()
    assert rc == 1
    assert "2026-12-08:ig:feed_principal" in captured.err
    assert "1 fallidas" in captured.out
    assert len(fb_published) == 1

    st = load_state(state_file)
    assert "2026-12-08:ig:stories_diarias" in st.executed_keys
    assert "2026-12-08:fb:publicacion_diaria" in st.executed_keys
    assert "2026-12-08:ig:feed_principal" not in st.executed_keys


def test_fb_urls_use_blog_path_and_reservas_for_comunidad_local() -> None:
    cfg = load_config(PROJECT_ROOT / "config")
    topic = load_backlog(PROJECT_ROOT / "data")[0]

    blog_task = ScheduledTask(
        idempotency_key="2026-12-07:fb:publicacion_diaria",
        run_date="2026-12-07",
        channel="fb",
        slot="publicacion_diaria",
        template_name="facebook/post_articulo_blog.md",
        topic_id=topic["id"],
        linked_wp_topic_id=topic["id"],
        requires_human_checkpoint=False,
        checkpoint_note="",
    )
    blog_deliv = generate_deliverable(blog_task, topic, cfg, PROJECT_ROOT / "templates")
    assert f"https://clubspinning.online/blog/{topic['slug']}/" in blog_deliv.api_payload["link"]

    local_task = ScheduledTask(
        idempotency_key="2026-12-08:fb:publicacion_diaria",
        run_date="2026-12-08",
        channel="fb",
        slot="publicacion_diaria",
        template_name="facebook/post_comunidad_local.md",
        topic_id=topic["id"],
        linked_wp_topic_id=None,
        requires_human_checkpoint=False,
        checkpoint_note="",
    )
    local_deliv = generate_deliverable(local_task, topic, cfg, PROJECT_ROOT / "templates")
    assert local_deliv.api_payload["link"].startswith("https://clubspinning.online/?")
    assert "#horarios" in local_deliv.api_payload["link"]


def test_check_public_media_url_rejects_html_fallback_and_accepts_mp4(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=10: _FakeHTTPResp({}, status=200, headers={"Content-Type": "text/html; charset=utf-8"}),
    )
    ok_html, detail_html = _check_public_media_url("https://clubspinning.online/media-preview/demo-reel.mp4")
    assert not ok_html
    assert "text/html" in detail_html

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=10: _FakeHTTPResp(
            {}, status=200, headers={"Content-Type": "video/mp4", "Content-Length": "2919576"}
        ),
    )
    ok_mp4, _ = _check_public_media_url("https://clubspinning.online/media-preview/demo-reel.mp4")
    assert ok_mp4


def test_dry_run_never_invokes_ffmpeg_even_when_auto_generate_reels_true(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AUTO_GENERATE_REELS", "true")

    def _forbid_ffmpeg(*args: object, **kwargs: object) -> object:
        raise AssertionError("No debe ejecutarse FFmpeg en modo --dry-run")

    monkeypatch.setattr("automation.cli.build_reel_mp4", _forbid_ffmpeg)

    rc = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-12-08",
            "--dry-run",
            "--out-dir",
            str(tmp_path / "out"),
            "--state-file",
            str(tmp_path / "state.json"),
            "--config-dir",
            str(PROJECT_ROOT / "config"),
            "--data-dir",
            str(PROJECT_ROOT / "data"),
            "--templates-dir",
            str(PROJECT_ROOT / "templates"),
        ]
    )
    assert rc == 0
