from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

from tests_e2e.conftest import (
    assert_clean_spanish_utf8,
    assert_valid_svg,
    build_clean_env,
    collect_outbox_artifacts,
    extract_http_payloads,
    extract_static_repo_refs,
    load_audit_entries,
    payload_body_dict,
    payload_channel,
    payload_text,
    repo_ref_exists,
    run_cli,
    scan_placeholders,
    scan_secrets,
    semantic_groups_present,
    stage_workspace,
    validate_f4_meta_and_env,
    validate_f4_neubox_cpanel_ssl_php,
    validate_f4_windows_execution,
    validate_f4_wp_hardening,
)


def test_t4_01_14_day_studio_launch_campaign_simulation(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    r_val = run_cli(
        ["validate", "--config-dir", "config", "--strict-secrets"], cwd=stage
    )
    assert r_val.returncode == 0, r_val.stderr

    sim_out = tmp_path / "launch_14d"
    r_sim = run_cli(
        [
            "simulate",
            "--start-date",
            "2026-11-23",
            "--days",
            "14",
            "--out-dir",
            str(sim_out),
        ],
        cwd=stage,
    )
    assert r_sim.returncode == 0, r_sim.stderr

    payloads = extract_http_payloads(sim_out)
    ig_count = sum(1 for p in payloads if payload_channel(p) == "ig")
    fb_count = sum(1 for p in payloads if payload_channel(p) == "fb")
    wp_posts = [p for p in payloads if "/wp-json/wp/v2/posts" in payload_text(p)]
    assert ig_count >= 14
    assert fb_count >= 14
    assert 4 <= len(wp_posts) <= 7

    artifacts = collect_outbox_artifacts(sim_out)
    assert len(artifacts["svg"]) >= 1, (
        "Expected >=1 rendered SVG infographic in 14d sim"
    )
    for svg_file in artifacts["svg"]:
        assert_valid_svg(svg_file)

    text_files = [
        p for k in ("md", "html", "json", "jsonl") for p in artifacts[k]
    ]
    assert len(text_files) >= 4, (
        f"Expected >=4 output text artifacts, got {len(text_files)}"
    )
    all_text = "\n".join(assert_clean_spanish_utf8(p) for p in text_files)
    assert "utm_source=" in all_text or "utm_campaign=" in all_text
    assert not scan_placeholders(
        all_text, allow_template_vars=False, allow_change_me=False
    )
    assert not scan_secrets(
        sim_out, ignore_dirs={".git", "__pycache__", ".pytest_cache"}
    )


def test_t4_02_neubox_preflight_and_wp_draft_payload_inspection(
    tmp_path: Path, workspace_root: Path
) -> None:
    doc04 = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    validate_f4_neubox_cpanel_ssl_php(doc04)
    validate_f4_wp_hardening(doc04)
    validate_f4_meta_and_env(doc04)
    validate_f4_windows_execution(doc04)

    stage = stage_workspace(tmp_path, source_root=workspace_root)
    assert (
        run_cli(
            ["validate", "--config-dir", "config", "--strict-secrets"], cwd=stage
        ).returncode
        == 0
    )

    out_wp = tmp_path / "wp_preflight_out"
    state_wp = tmp_path / "wp_preflight_state.json"
    r_wp = run_cli(
        [
            "run-cycle",
            "--channel",
            "wp",
            "--date",
            "2026-11-23",
            "--dry-run",
            "--out-dir",
            str(out_wp),
            "--state-file",
            str(state_wp),
        ],
        cwd=stage,
    )
    assert r_wp.returncode == 0, r_wp.stderr

    payloads = extract_http_payloads(out_wp)
    post_payloads = [
        p
        for p in payloads
        if "/wp-json/wp/v2/posts"
        in str(p.get("url") or p.get("endpoint") or p.get("target_url") or "")
    ]
    assert post_payloads, "Expected simulated WP /wp-json/wp/v2/posts payload"
    for p in post_payloads:
        target_url = str(
            p.get("url") or p.get("endpoint") or p.get("target_url") or ""
        )
        body = payload_body_dict(p)
        assert target_url.startswith("https://"), (
            f"WP endpoint must start with https://, got {target_url!r}"
        )
        assert "clubspinning.online" in target_url, (
            f"WP endpoint unexpected host: {target_url!r}"
        )
        assert body.get("status") == "draft", (
            f"Expected WP draft status, got {body.get('status')!r}"
        )

    r_live_refused = run_cli(
        [
            "run-cycle",
            "--channel",
            "wp",
            "--date",
            "2026-11-23",
            "--live",
            "--out-dir",
            str(tmp_path / "wp_live_refused"),
            "--state-file",
            str(tmp_path / "wp_live_refused.json"),
        ],
        cwd=stage,
    )
    assert r_live_refused.returncode != 0


def test_t4_03_weekly_kpi_review_and_funnel_audit_workflow(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    sim_out = tmp_path / "week_sim"
    assert (
        run_cli(
            [
                "simulate",
                "--start-date",
                "2026-11-23",
                "--days",
                "7",
                "--out-dir",
                str(sim_out),
            ],
            cwd=stage,
        ).returncode
        == 0
    )

    kpi_out = tmp_path / "week_kpi"
    r_kpi = run_cli(
        [
            "weekly-report",
            "--metrics",
            "data/sample_metrics.json",
            "--date",
            "2026-11-30",
            "--out-dir",
            str(kpi_out),
            "--dry-run",
        ],
        cwd=stage,
    )
    assert r_kpi.returncode == 0, r_kpi.stderr
    md_files = collect_outbox_artifacts(kpi_out)["md"]
    assert md_files
    scorecard = "\n".join(assert_clean_spanish_utf8(p) for p in md_files)
    missing = semantic_groups_present(
        scorecard,
        {
            "sends_reach": [r"sends|envios|compartidos", r"reach|alcance"],
            "saves": [r"saves|guardados"],
            "dm": [r"dm|mensajes|consultas"],
            "bookings": [r"reserv|primera\s+rodada|clase\s+muestra"],
            "show_up": [r"show[- ]?up|asistencia"],
            "wp_conv": [r"wp|wordpress|organico|whatsapp"],
        },
    )
    assert not missing, f"Weekly KPI scorecard missing fields: {missing}"
    assert not scan_secrets(
        kpi_out, ignore_dirs={".git", "__pycache__", ".pytest_cache"}
    )


def test_t4_04_zero_secret_clean_clone_validation_gate(
    tmp_path: Path, workspace_root: Path
) -> None:
    clone = stage_workspace(
        tmp_path,
        folder_name="Club Spinning Clean Clone",
        include_docs=True,
        source_root=workspace_root,
    )
    assert not (clone / ".env").exists()
    assert not (clone / "outbox").exists()
    assert not (clone / "state").exists()
    assert not scan_secrets(clone)

    doc03_path = clone / "docs/03_estrategia_automatizaciones_agente.md"
    readme_path = clone / "README.md"
    doc03 = assert_clean_spanish_utf8(doc03_path)
    readme = assert_clean_spanish_utf8(readme_path)
    doc03_refs = extract_static_repo_refs(doc03)
    readme_refs = extract_static_repo_refs(readme)
    assert len(set(doc03_refs) | set(readme_refs)) >= 8
    missing_d3 = [
        r
        for r in doc03_refs
        if not repo_ref_exists(r, workspace_root=clone, doc_path=doc03_path)
    ]
    missing_rm = [
        r
        for r in readme_refs
        if not repo_ref_exists(r, workspace_root=clone, doc_path=readme_path)
    ]
    assert not missing_d3, f"Missing docs/03 refs in clean clone: {missing_d3}"
    assert not missing_rm, f"Missing README.md refs in clean clone: {missing_rm}"

    assert run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=clone).returncode == 0
    assert (
        run_cli(
            [
                "run-cycle",
                "--date",
                "2026-11-23",
                "--channel",
                "all",
                "--dry-run",
                "--out-dir",
                str(tmp_path / "clone_out"),
                "--state-file",
                str(tmp_path / "clone_state.json"),
            ],
            cwd=clone,
        ).returncode
        == 0
    )
    assert (
        run_cli(
            [
                "weekly-report",
                "--metrics",
                "data/sample_metrics.json",
                "--date",
                "2026-11-30",
                "--out-dir",
                str(tmp_path / "clone_kpi"),
            ],
            cwd=clone,
        ).returncode
        == 0
    )
    unit = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q"],
        cwd=str(clone),
        env=build_clean_env(clone),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
    )
    assert unit.returncode == 0, unit.stdout + "\n" + unit.stderr


def test_t4_05_multi_day_operator_routine_with_crash_retry_recovery(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(
        tmp_path,
        folder_name="Mkt Organico Operacion Diaria",
        source_root=workspace_root,
    )
    out_dir = tmp_path / "operator_outbox"
    state_file = tmp_path / "operator_state" / "cadence_state.json"

    start = dt.date(2026, 11, 23)  # Monday
    # Day 1 (Mon)
    assert (
        run_cli(
            [
                "run-cycle",
                "--date",
                start.isoformat(),
                "--channel",
                "all",
                "--dry-run",
                "--out-dir",
                str(out_dir),
                "--state-file",
                str(state_file),
            ],
            cwd=stage,
        ).returncode
        == 0
    )

    # Day 2 (Tue) first run
    day2 = (start + dt.timedelta(days=1)).isoformat()
    assert (
        run_cli(
            [
                "run-cycle",
                "--date",
                day2,
                "--channel",
                "all",
                "--dry-run",
                "--out-dir",
                str(out_dir),
                "--state-file",
                str(state_file),
            ],
            cwd=stage,
        ).returncode
        == 0
    )
    payloads_after_day2 = len(extract_http_payloads(out_dir))
    files_after_day2 = {
        p for k, lst in collect_outbox_artifacts(out_dir).items() if k != "jsonl" for p in lst
    }

    # Day 2 crash/cron retry (must be idempotent: 0 duplicate posts)
    assert (
        run_cli(
            [
                "run-cycle",
                "--date",
                day2,
                "--channel",
                "all",
                "--dry-run",
                "--out-dir",
                str(out_dir),
                "--state-file",
                str(state_file),
            ],
            cwd=stage,
        ).returncode
        == 0
    )
    assert len(extract_http_payloads(out_dir)) == payloads_after_day2
    assert {
        p for k, lst in collect_outbox_artifacts(out_dir).items() if k != "jsonl" for p in lst
    } == files_after_day2

    # Days 3 & 4 (Wed & Thu)
    for offset in (2, 3):
        d_str = (start + dt.timedelta(days=offset)).isoformat()
        assert (
            run_cli(
                [
                    "run-cycle",
                    "--date",
                    d_str,
                    "--channel",
                    "all",
                    "--dry-run",
                    "--out-dir",
                    str(out_dir),
                    "--state-file",
                    str(state_file),
                ],
                cwd=stage,
            ).returncode
            == 0
        )

    # Day 7 weekly report
    day7 = (start + dt.timedelta(days=6)).isoformat()
    assert (
        run_cli(
            [
                "weekly-report",
                "--metrics",
                "data/sample_metrics.json",
                "--date",
                day7,
                "--out-dir",
                str(out_dir),
                "--dry-run",
            ],
            cwd=stage,
        ).returncode
        == 0
    )

    all_payloads = extract_http_payloads(out_dir)
    wp_posts = [
        p
        for p in all_payloads
        if "/wp-json/wp/v2/posts"
        in str(p.get("url") or p.get("endpoint") or p.get("target_url") or "")
    ]
    assert len(wp_posts) == 2, f"Expected 2 WP posts over Days 1-4, got {len(wp_posts)}"
    ig_checked = 0
    fb_checked = 0
    for rec in all_payloads:
        ch = payload_channel(rec)
        if ch == "ig":
            body = payload_body_dict(rec)
            caption = str(body.get("caption", ""))
            assert len(caption) <= 2200
            assert len(re.findall(r"#\w+", caption)) <= 30
            assert len(re.findall(r"@\w+", caption)) <= 20
            children = body.get("children")
            if isinstance(children, list):
                assert 2 <= len(children) <= 10
            elif isinstance(children, str) and children.strip():
                assert 2 <= len([c.strip() for c in children.split(",") if c.strip()]) <= 10
            if str(body.get("media_type", "")).upper() in {"REELS", "STORIES"}:
                assert "alt_text" not in body
            assert "scheduled_publish_time" not in body
            ig_checked += 1
        elif ch == "fb":
            fb_checked += 1
    assert ig_checked >= 4, f"Expected >=4 IG payloads over Days 1-4, got {ig_checked}"
    assert fb_checked >= 4, f"Expected >=4 FB payloads over Days 1-4, got {fb_checked}"

    audit = load_audit_entries(out_dir)
    assert audit
    assert not scan_secrets(
        out_dir, ignore_dirs={".git", "__pycache__", ".pytest_cache"}
    )
