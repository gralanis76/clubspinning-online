"""Pruebas end-to-end del CLI en modo dry-run, bloqueos --live, cero red y consola Windows cp1252."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request

import pytest

from automation.cadence_engine import ScheduledTask
from automation.cli import main as cli_main
from automation.config_loader import load_config
from automation.content_generator import generate_deliverable, load_backlog
from automation.publishers import LivePublisher, PublishContext, PublishError


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(args: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "automation.cli", *args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def test_cli_validate_exits_zero() -> None:
    proc = _run_cli(["validate", "--config-dir", "config", "--strict-secrets"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "Validación completada exitosamente" in proc.stdout


def test_cli_run_cycle_dry_run_artifacts(tmp_path: Path) -> None:
    out_dir = tmp_path / "outbox"
    state_file = tmp_path / "state" / "cadence_state.json"

    proc = _run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--dry-run",
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ]
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert state_file.exists()

    day_dir = out_dir / "2026-11-24"
    payload_files = list((day_dir / "payloads").glob("*.json"))
    assert len(payload_files) >= 4  # 1 WP + 2 IG + 1 FB

    all_urls: list[str] = []
    for pf in payload_files:
        doc = json.loads(pf.read_text(encoding="utf-8"))
        for req in doc["requests"]:
            all_urls.append(req["url"])

    assert any("/wp-json/wp/v2/media" in u for u in all_urls)
    assert any("/wp-json/wp/v2/posts" in u for u in all_urls)
    assert any("/media" in u and "graph.facebook.com" in u for u in all_urls)
    assert any("/media_publish" in u and "graph.facebook.com" in u for u in all_urls)
    assert any("/feed" in u and "graph.facebook.com" in u for u in all_urls)

    audit_path = out_dir / "audit.jsonl"
    assert audit_path.exists()
    audit_text = audit_path.read_text(encoding="utf-8")
    assert "CHANGE_ME_" not in audit_text or "remote_id" in audit_text


def test_cli_simulate_7_days_isolated(tmp_path: Path) -> None:
    sim_dir = tmp_path / "sim"
    proc = _run_cli(
        [
            "simulate",
            "--start-date",
            "2026-11-24",
            "--days",
            "7",
            "--out-dir",
            str(sim_dir),
        ]
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout

    summary_json = json.loads((sim_dir / "simulation_summary.json").read_text(encoding="utf-8"))
    summary_md = (sim_dir / "simulation_summary.md").read_text(encoding="utf-8")
    assert 2 <= summary_json["wp_articles_count"] <= 3
    assert summary_json["ig_tasks_count"] == 14  # 2 slots/día * 7 días
    assert summary_json["fb_tasks_count"] == 7   # 1 slot/día * 7 días
    assert summary_json["kpi_reports_count"] == 1
    assert "Simulación Orgánica de 7 Días" in summary_md

    # El workspace raíz nunca debe haber recibido state/ o outbox/
    assert not (PROJECT_ROOT / "state").exists()
    assert not (PROJECT_ROOT / "outbox").exists()


def test_cli_weekly_report_dry_run(tmp_path: Path) -> None:
    kpi_dir = tmp_path / "kpi"
    proc = _run_cli(
        [
            "weekly-report",
            "--metrics",
            "data/sample_metrics.json",
            "--date",
            "2026-11-24",
            "--out-dir",
            str(kpi_dir),
            "--dry-run",
        ]
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    md_file = kpi_dir / "weekly_kpi_2026-11-24.md"
    assert md_file.exists()
    report_text = md_file.read_text(encoding="utf-8")
    for expected in (
        "Sends/Reach",
        "Saves/Reach",
        "DM Trial Inquiries",
        "Booked First Rides",
        "Show-up %",
        "WP Organic Sessions -> WhatsApp/Reserva",
    ):
        assert expected in report_text


def test_cli_live_mode_blocked_without_allow_flag_and_tokens(tmp_path: Path) -> None:
    out_dir = tmp_path / "outbox"
    state_file = tmp_path / "state.json"

    # Modo fallo 1: ALLOW_LIVE_PUBLISH no definido o false
    env1 = os.environ.copy()
    env1["ALLOW_LIVE_PUBLISH"] = "false"
    proc1 = _run_cli(
        ["run-cycle", "--date", "2026-11-24", "--live", "--out-dir", str(out_dir), "--state-file", str(state_file)],
        env=env1,
    )
    assert proc1.returncode != 0
    assert "ALLOW_LIVE_PUBLISH" in proc1.stderr

    # Modo fallo 2: ALLOW_LIVE_PUBLISH=true pero placeholders / tokens faltantes
    env2 = os.environ.copy()
    env2["ALLOW_LIVE_PUBLISH"] = "true"
    env2["WP_USERNAME"] = "CHANGE_ME_user"
    env2["WP_APP_PASSWORD"] = "CHANGE_ME_pass"
    env2["META_ACCESS_TOKEN"] = "CHANGE_ME_tok"
    proc2 = _run_cli(
        ["run-cycle", "--date", "2026-11-24", "--live", "--out-dir", str(out_dir), "--state-file", str(state_file)],
        env=env2,
    )
    assert proc2.returncode != 0
    assert "placeholder" in proc2.stderr.lower() or "credenciales" in proc2.stderr.lower()

    # Modo fallo 3: ALLOW_LIVE_PUBLISH=true + tokens sintéticos no vacíos + WP_BASE_URL con http://
    cfg_copy = tmp_path / "config"
    shutil.copytree(PROJECT_ROOT / "config", cfg_copy)
    env3 = os.environ.copy()
    env3["ALLOW_LIVE_PUBLISH"] = "true"
    env3["WP_BASE_URL"] = "http://clubspinning.online"
    env3["WP_USERNAME"] = "bot_user"
    env3["WP_APP_PASSWORD"] = "synthetic_app_pass_value"
    env3["META_IG_USER_ID"] = "17841400000000000"
    env3["META_PAGE_ID"] = "100000000000000"
    env3["META_ACCESS_TOKEN"] = "synthetic_non_empty_value"
    proc3 = _run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--live",
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
            "--config-dir",
            str(cfg_copy),
        ],
        env=env3,
    )
    assert proc3.returncode != 0
    assert "HTTPS" in proc3.stderr


def test_cli_zero_network_calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _forbid_network(*args: object, **kwargs: object) -> object:
        raise AssertionError("No se permite acceso de red en modo offline/dry-run")

    monkeypatch.setattr(urllib.request, "urlopen", _forbid_network)

    assert cli_main(["validate", "--workspace", str(PROJECT_ROOT), "--config-dir", str(PROJECT_ROOT / "config")]) == 0
    assert (
        cli_main(
            [
                "run-cycle",
                "--date",
                "2026-11-24",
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
        == 0
    )
    assert (
        cli_main(
            [
                "simulate",
                "--start-date",
                "2026-11-24",
                "--days",
                "3",
                "--out-dir",
                str(tmp_path / "sim"),
                "--config-dir",
                str(PROJECT_ROOT / "config"),
                "--data-dir",
                str(PROJECT_ROOT / "data"),
                "--templates-dir",
                str(PROJECT_ROOT / "templates"),
            ]
        )
        == 0
    )
    assert (
        cli_main(
            [
                "weekly-report",
                "--metrics",
                str(PROJECT_ROOT / "data" / "sample_metrics.json"),
                "--date",
                "2026-11-24",
                "--out-dir",
                str(tmp_path / "kpi"),
                "--config-dir",
                str(PROJECT_ROOT / "config"),
                "--dry-run",
            ]
        )
        == 0
    )


def test_cli_survives_windows_cp1252_without_pythonutf8(tmp_path: Path) -> None:
    env = os.environ.copy()
    env.pop("PYTHONUTF8", None)
    env.pop("PYTHONIOENCODING", None)

    out_dir = tmp_path / "out_cp1252"
    state_file = tmp_path / "state_cp1252.json"
    kpi_dir = tmp_path / "kpi_cp1252"

    proc_run = _run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--dry-run",
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ],
        env=env,
    )
    assert proc_run.returncode == 0, proc_run.stderr
    assert "UnicodeEncodeError" not in proc_run.stderr
    assert "UnicodeDecodeError" not in proc_run.stderr

    proc_kpi = _run_cli(
        [
            "weekly-report",
            "--metrics",
            "data/sample_metrics.json",
            "--date",
            "2026-11-24",
            "--out-dir",
            str(kpi_dir),
            "--dry-run",
        ],
        env=env,
    )
    assert proc_kpi.returncode == 0, proc_kpi.stderr
    assert "UnicodeEncodeError" not in proc_kpi.stderr

    # Verificar que los archivos en disco mantienen acentos españoles UTF-8 intactos
    md_files = list((out_dir / "2026-11-24").glob("*.md"))
    assert md_files
    sample_md = md_files[0].read_text(encoding="utf-8")
    assert any(ch in sample_md for ch in ("á", "é", "í", "ó", "ú", "ñ", "¿"))


class _FakeHTTPResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None


def _live_env_vars(monkeypatch: pytest.MonkeyPatch, *, wp_user: str = "club") -> dict[str, str]:
    values = {
        "ALLOW_LIVE_PUBLISH": "true",
        "WP_BASE_URL": "https://clubspinning.online",
        "WP_USERNAME": wp_user,
        "WP_APP_PASSWORD": "synthetic_wp_app_password_secret",
        "WP_DEFAULT_STATUS": "publish",
        "META_IG_USER_ID": "17841499887766",
        "META_PAGE_ID": "100000000000123",
        "META_ACCESS_TOKEN": "EAA" + "SyntheticLiveTokenValue1234567890",
    }
    for k, v in values.items():
        monkeypatch.setenv(k, v)
    return values


def test_live_publisher_ig_carousel_and_stories_chains_real_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secrets = _live_env_vars(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda _secs: None)

    recorded_calls: list[dict[str, object]] = []
    poll_counts: dict[str, int] = {}
    seq = {"n": 0}

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResponse:
        method = req.get_method()
        url = req.full_url
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        recorded_calls.append(
            {
                "method": method,
                "url": url,
                "headers": dict(req.header_items()),
                "body": body,
            }
        )
        if method == "POST" and url.endswith("/media"):
            seq["n"] += 1
            if body and body.get("is_carousel_item"):
                return _FakeHTTPResponse({"id": f"REAL_CHILD_{seq['n']}"})
            if body and body.get("media_type") == "CAROUSEL":
                return _FakeHTTPResponse({"id": "REAL_CAROUSEL_PARENT"})
            if body and body.get("media_type") == "STORIES":
                return _FakeHTTPResponse({"id": "REAL_STORY_CONTAINER"})
            return _FakeHTTPResponse({"id": f"REAL_MEDIA_{seq['n']}"})
        if method == "GET" and "fields=status_code" in url:
            cid = url.split("/v25.0/")[1].split("?")[0]
            poll_counts[cid] = poll_counts.get(cid, 0) + 1
            # Primer sondeo devuelve IN_PROGRESS, segundo FINISHED
            status = "IN_PROGRESS" if poll_counts[cid] == 1 else "FINISHED"
            return _FakeHTTPResponse({"id": cid, "status_code": status})
        if method == "POST" and url.endswith("/media_publish"):
            cid = (body or {}).get("creation_id")
            return _FakeHTTPResponse({"id": f"PUBLISHED_{cid}"})
        raise AssertionError(f"Llamada inesperada: {method} {url}")

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    out_dir = tmp_path / "live_out"
    state_file = tmp_path / "live_state.json"
    # 2026-11-23 es lunes -> stories_diarias (STORIES) + feed_principal (CAROUSEL)
    rc = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "ig",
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
    assert rc == 0

    carousel_calls = [
        c for c in recorded_calls if c["method"] == "POST" and isinstance(c["body"], dict) and c["body"].get("media_type") == "CAROUSEL"
    ]
    assert len(carousel_calls) == 1
    sent_children = carousel_calls[0]["body"]["children"]
    assert len(sent_children) >= 2
    assert all(cid.startswith("REAL_CHILD_") for cid in sent_children)
    assert not any(cid.startswith("1790000") for cid in sent_children)

    status_urls = [str(c["url"]) for c in recorded_calls if c["method"] == "GET"]
    assert any("REAL_STORY_CONTAINER?fields=status_code" in u for u in status_urls)
    assert any("REAL_CAROUSEL_PARENT?fields=status_code" in u for u in status_urls)
    assert not any("179888" in u or "179999" in u for u in status_urls)

    pub_bodies = [c["body"] for c in recorded_calls if str(c["url"]).endswith("/media_publish")]
    assert {"creation_id": "REAL_STORY_CONTAINER"} in pub_bodies
    assert {"creation_id": "REAL_CAROUSEL_PARENT"} in pub_bodies

    # Verificar payloads/*.json y audit.jsonl sin secretos ni IDs falsos
    payload_files = sorted((out_dir / "2026-11-23" / "payloads").glob("*.json"))
    assert len(payload_files) == 2
    for pf in payload_files:
        txt = pf.read_text(encoding="utf-8")
        assert secrets["META_ACCESS_TOKEN"] not in txt
        assert "1790000" not in txt
        assert "179888" not in txt
        assert "179999" not in txt

    audit_txt = (out_dir / "audit.jsonl").read_text(encoding="utf-8")
    assert secrets["META_ACCESS_TOKEN"] not in audit_txt
    assert "PUBLISHED_REAL_CAROUSEL_PARENT" in audit_txt
    assert "PUBLISHED_REAL_STORY_CONTAINER" in audit_txt


def test_live_publisher_ig_reels_and_error_handling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secrets = _live_env_vars(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda _secs: None)

    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    topic = backlog[0]
    task = ScheduledTask(
        idempotency_key="2026-11-24:ig:feed_principal",
        run_date="2026-11-24",
        channel="ig",
        slot="feed_principal",
        template_name="instagram/reel_script.md",
        topic_id=topic["id"],
        linked_wp_topic_id=None,
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    deliverable = generate_deliverable(task, topic, cfg, PROJECT_ROOT / "templates")
    ctx = PublishContext(config=cfg, out_dir=tmp_path / "reels_out", run_date="2026-11-24", live=True)

    # 1) Éxito con polling IN_PROGRESS -> FINISHED
    calls: list[tuple[str, str, dict | None]] = []
    polls = {"n": 0}

    def _reels_ok(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResponse:
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        calls.append((req.get_method(), req.full_url, body))
        if req.full_url.endswith("/media"):
            return _FakeHTTPResponse({"id": "REAL_REEL_777"})
        if "fields=status_code" in req.full_url:
            polls["n"] += 1
            return _FakeHTTPResponse({"id": "REAL_REEL_777", "status_code": "IN_PROGRESS" if polls["n"] == 1 else "FINISHED"})
        if req.full_url.endswith("/media_publish"):
            return _FakeHTTPResponse({"id": "PUBLISHED_REEL_777"})
        raise AssertionError(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _reels_ok)
    res = LivePublisher(max_status_polls=3, status_poll_interval=0.0).publish(deliverable, ctx)
    assert res.remote_id == "PUBLISHED_REEL_777"
    assert calls[1][1].endswith("/v25.0/REAL_REEL_777?fields=status_code")
    assert calls[2][1].endswith("/v25.0/REAL_REEL_777?fields=status_code")
    assert calls[3][2] == {"creation_id": "REAL_REEL_777"}
    assert secrets["META_ACCESS_TOKEN"] not in json.dumps(res.simulated_requests)

    # 2) Error de contenedor ("ERROR") no debe llamar media_publish
    def _reels_error(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResponse:
        if req.full_url.endswith("/media"):
            return _FakeHTTPResponse({"id": "BAD_REEL_1"})
        if "fields=status_code" in req.full_url:
            return _FakeHTTPResponse({"id": "BAD_REEL_1", "status_code": "ERROR"})
        raise AssertionError("No debía llamar media_publish tras ERROR")

    monkeypatch.setattr(urllib.request, "urlopen", _reels_error)
    with pytest.raises(PublishError, match="ERROR"):
        LivePublisher(max_status_polls=3, status_poll_interval=0.0).publish(deliverable, ctx)

    # 3) Error EXPIRED no debe llamar media_publish
    def _reels_expired(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResponse:
        if req.full_url.endswith("/media"):
            return _FakeHTTPResponse({"id": "EXP_REEL_1"})
        if "fields=status_code" in req.full_url:
            return _FakeHTTPResponse({"id": "EXP_REEL_1", "status_code": "EXPIRED"})
        raise AssertionError("No debía llamar media_publish tras EXPIRED")

    monkeypatch.setattr(urllib.request, "urlopen", _reels_expired)
    with pytest.raises(PublishError, match="EXPIRED"):
        LivePublisher(max_status_polls=3, status_poll_interval=0.0).publish(deliverable, ctx)

    # 4) Timeout tras agotar max_status_polls en IN_PROGRESS
    def _reels_timeout(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResponse:
        if req.full_url.endswith("/media"):
            return _FakeHTTPResponse({"id": "SLOW_REEL_1"})
        if "fields=status_code" in req.full_url:
            return _FakeHTTPResponse({"id": "SLOW_REEL_1", "status_code": "IN_PROGRESS"})
        raise AssertionError("No debía llamar media_publish tras timeout")

    monkeypatch.setattr(urllib.request, "urlopen", _reels_timeout)
    with pytest.raises(PublishError, match="Timeout"):
        LivePublisher(max_status_polls=2, status_poll_interval=0.0).publish(deliverable, ctx)


def test_live_publisher_ig_single_image_chains_real_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secrets = _live_env_vars(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda _secs: None)

    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    topic = backlog[1]
    task = ScheduledTask(
        idempotency_key="2026-11-25:ig:feed_principal",
        run_date="2026-11-25",
        channel="ig",
        slot="feed_principal",
        template_name="instagram/caption_local.md",
        topic_id=topic["id"],
        linked_wp_topic_id=None,
        requires_human_checkpoint=True,
        checkpoint_note="",
    )
    deliverable = generate_deliverable(task, topic, cfg, PROJECT_ROOT / "templates")
    assert deliverable.api_payload["media_type"] == "IMAGE"
    ctx = PublishContext(config=cfg, out_dir=tmp_path / "img_out", run_date="2026-11-25", live=True)

    calls: list[tuple[str, str, dict | None]] = []

    def _image_ok(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResponse:
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        calls.append((req.get_method(), req.full_url, body))
        if req.full_url.endswith("/media"):
            return _FakeHTTPResponse({"id": "REAL_IMAGE_901"})
        if "fields=status_code" in req.full_url:
            return _FakeHTTPResponse({"id": "REAL_IMAGE_901", "status_code": "FINISHED"})
        if req.full_url.endswith("/media_publish"):
            return _FakeHTTPResponse({"id": "PUBLISHED_IMAGE_901"})
        raise AssertionError(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _image_ok)
    res = LivePublisher(max_status_polls=3, status_poll_interval=0.0).publish(deliverable, ctx)
    assert res.remote_id == "PUBLISHED_IMAGE_901"
    assert calls[0][2]["media_type"] == "IMAGE"
    assert calls[1][1].endswith("/v25.0/REAL_IMAGE_901?fields=status_code")
    assert calls[2][2] == {"creation_id": "REAL_IMAGE_901"}
    assert "179888" not in json.dumps(res.simulated_requests)
    assert secrets["META_ACCESS_TOKEN"] not in json.dumps(res.simulated_requests)


def test_live_publisher_wp_draft_override_and_fb_payload_accuracy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Usar WP_USERNAME corto ("club") para validar además que no corrompa URLs ni texto
    secrets = _live_env_vars(monkeypatch, wp_user="club")

    wp_calls: list[dict[str, object]] = []
    fb_calls: list[dict[str, object]] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 30) -> _FakeHTTPResponse:
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        rec = {"method": req.get_method(), "url": req.full_url, "body": body}
        if "wp-json/wp/v2" in req.full_url:
            wp_calls.append(rec)
            return _FakeHTTPResponse({"id": 4567, "status": body["status"]})
        if "graph.facebook.com" in req.full_url:
            fb_calls.append(rec)
            return _FakeHTTPResponse({"id": "FB_POST_999"})
        raise AssertionError(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    out_dir = tmp_path / "wp_fb_live"
    state_file = tmp_path / "wp_fb_state.json"

    # Ejecutar WP + FB en live (allow_live_wp_publish=False debe forzar status='draft' aunque WP_DEFAULT_STATUS='publish')
    for ch in ("wp", "fb"):
        rc = cli_main(
            [
                "run-cycle",
                "--date",
                "2026-11-24",
                "--channel",
                ch,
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
        assert rc == 0

    assert len(wp_calls) == 1
    assert wp_calls[0]["url"] == "https://clubspinning.online/wp-json/wp/v2/posts"
    assert wp_calls[0]["body"]["status"] == "draft"

    wp_payload_file = out_dir / "2026-11-24" / "payloads" / "2026-11-24_wp_articulo_principal.json"
    wp_doc = json.loads(wp_payload_file.read_text(encoding="utf-8"))
    assert len(wp_doc["requests"]) == 1
    assert wp_doc["requests"][0]["step"] == "wp_create_post"
    assert wp_doc["requests"][0]["body"]["status"] == "draft"
    assert "featured_media" not in wp_doc["requests"][0]["body"]
    assert "clubspinning.online" in wp_doc["requests"][0]["url"]
    assert "***REDACTED***spinning" not in wp_payload_file.read_text(encoding="utf-8")

    assert len(fb_calls) == 1
    assert fb_calls[0]["url"] == "https://graph.facebook.com/v25.0/100000000000123/feed"

    audit_txt = (out_dir / "audit.jsonl").read_text(encoding="utf-8")
    assert secrets["WP_APP_PASSWORD"] not in audit_txt
    assert secrets["META_ACCESS_TOKEN"] not in audit_txt
    assert "***REDACTED***spinning" not in audit_txt
