from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from tests_e2e.conftest import (
    CLI_SUBCOMMANDS,
    CORE_DOC_PATHS,
    EXPECTED_TEMPLATE_PATHS,
    assert_clean_spanish_utf8,
    assert_valid_svg,
    collect_outbox_artifacts,
    extract_documented_cli_subcommands,
    extract_http_payloads,
    extract_static_repo_refs,
    find_unresolved_placeholders,
    is_natural_spanish,
    load_audit_entries,
    mutate_json,
    normalize_es,
    parse_cli_help_subcommands,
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
    validate_f4_wp_hardening,
)


def _snapshot_tree(root: Path) -> set[str]:
    skip = {"__pycache__", ".pytest_cache", ".git", "tests_e2e"}
    items: set[str] = set()
    for p in root.rglob("*"):
        if any(part in skip for part in p.parts):
            continue
        items.add(str(p.relative_to(root)))
    return items


def test_t3_01_config_mutation_propagates_to_all_channels(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    marker_name = "BiciFuego Estudio"
    marker_colonia = "Colonia Del Valle Sur"
    marker_url = "https://clubspinning.online/prueba-e2e"
    marker_medium = "organico_e2e_test"
    marker_hashtag = "#E2ESpinningPrueba"

    def _mutate_studio(d: dict[str, Any]) -> dict[str, Any]:
        updated = json.loads(json.dumps(d))
        updated["nombre"] = marker_name
        updated["colonia"] = marker_colonia
        updated["url_reservas"] = marker_url
        updated["whatsapp_e164"] = "+525599887766"
        updated["whatsapp_url_base"] = "https://wa.me/525599887766"
        updated["hashtags_locales"] = [marker_hashtag, "#DelValleE2E"]
        utm = updated.get("utm_defaults")
        if isinstance(utm, dict):
            utm["utm_medium"] = marker_medium
        return updated

    mutate_json(stage / "config/studio.example.json", _mutate_studio)
    out_dir = tmp_path / "out_prop"
    state_file = tmp_path / "state_prop.json"
    res = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "all",
            "--dry-run",
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ],
        cwd=stage,
    )
    assert res.returncode == 0, res.stderr
    payloads = extract_http_payloads(out_dir)
    artifacts = collect_outbox_artifacts(out_dir)

    def _channel_blob(ch: str) -> str:
        ch_payloads = [p for p in payloads if payload_channel(p) == ch]
        assert ch_payloads, f"Missing simulated payloads for channel {ch}"
        parts = [payload_text(p) for p in ch_payloads]
        for k in ("md", "html", "json"):
            for p in artifacts[k]:
                rel_parts = {part.lower() for part in p.relative_to(out_dir).parts}
                if ch in rel_parts or p.name.lower().startswith(f"{ch}_"):
                    parts.append(p.read_text(encoding="utf-8", errors="replace"))
        return "\n".join(parts)

    wp_blob = _channel_blob("wp")
    ig_blob = _channel_blob("ig")
    fb_blob = _channel_blob("fb")
    for ch_name, blob in (("wp", wp_blob), ("ig", ig_blob), ("fb", fb_blob)):
        assert marker_name in blob, f"{ch_name} missing mutated studio nombre"
        assert marker_colonia in blob, f"{ch_name} missing mutated colonia"
        assert marker_medium in blob, f"{ch_name} missing mutated utm_medium"
        assert "525599887766" in blob, f"{ch_name} missing mutated whatsapp"
    assert marker_url in wp_blob and marker_url in ig_blob
    assert marker_hashtag in ig_blob


def test_t3_02_backlog_and_wp_templates_drive_multi_format_articles(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "sim_wp_formats"
    res = run_cli(
        [
            "simulate",
            "--start-date",
            "2026-11-23",
            "--days",
            "7",
            "--out-dir",
            str(out_dir),
        ],
        cwd=stage,
    )
    assert res.returncode == 0, res.stderr
    payloads = extract_http_payloads(out_dir)
    wp_posts = [p for p in payloads if "/wp-json/wp/v2/posts" in payload_text(p)]
    assert 2 <= len(wp_posts) <= 4, f"Expected 2-4 WP posts in 7d, got {len(wp_posts)}"
    artifacts = collect_outbox_artifacts(out_dir)
    assert len(artifacts["svg"]) >= 1, "Expected >=1 rendered SVG infographic in out_dir"
    for svg_file in artifacts["svg"]:
        assert_valid_svg(svg_file)
    assert_valid_svg(
        stage / "templates/wordpress/infografia_base.svg",
        allow_template_vars=True,
    )


def test_t3_03_blog_to_social_flywheel_links_wp_and_social(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "sim_flywheel"
    res = run_cli(
        [
            "simulate",
            "--start-date",
            "2026-11-23",
            "--days",
            "7",
            "--out-dir",
            str(out_dir),
        ],
        cwd=stage,
    )
    assert res.returncode == 0, res.stderr
    artifacts = collect_outbox_artifacts(out_dir)
    combined = "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for k in ("md", "html", "json")
        for p in artifacts[k]
    )
    assert "clubspinning.online" in combined
    assert "utm_source=" in combined or "utm_campaign=" in combined
    missing = semantic_groups_present(
        combined,
        {"local_cta": [r"clase\s+(?:muestra|de\s+prueba)|primera\s+rodada|reserv|whatsapp|dm"]},
    )
    assert not missing


def test_t3_04_daily_stories_and_in_person_cta_coverage(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "sim_daily_social"
    res = run_cli(
        [
            "simulate",
            "--start-date",
            "2026-11-23",
            "--days",
            "7",
            "--out-dir",
            str(out_dir),
        ],
        cwd=stage,
    )
    assert res.returncode == 0, res.stderr
    payloads = extract_http_payloads(out_dir)
    ig_count = sum(1 for p in payloads if payload_channel(p) == "ig")
    fb_count = sum(1 for p in payloads if payload_channel(p) == "fb")
    stories_payloads = [
        p
        for p in payloads
        if payload_channel(p) == "ig"
        and str(payload_body_dict(p).get("media_type", "")).upper() == "STORIES"
    ]
    assert ig_count >= 7, f"Expected >=7 IG payloads over 7d, got {ig_count}"
    assert fb_count >= 7, f"Expected >=7 FB payloads over 7d, got {fb_count}"
    assert len(stories_payloads) >= 7, (
        f"Expected >=7 IG STORIES payloads over 7d, got {len(stories_payloads)}"
    )
    artifacts = collect_outbox_artifacts(out_dir)
    assert len(artifacts["md"]) >= 1, "Expected generated Markdown copy in 7d sim"
    md_copy = "\n".join(assert_clean_spanish_utf8(p) for p in artifacts["md"])
    missing = semantic_groups_present(
        md_copy,
        {
            "in_person_cta": [
                r"clase\s+(?:muestra|de\s+prueba)|primera\s+rodada|presencial|bici"
            ],
            "dm_or_booking": [r"\bdm\b|whatsapp|reserv"],
        },
    )
    assert not missing, f"7d daily social outputs missing studio CTA cues: {missing}"


def test_t3_05_cadence_to_dry_run_publishers_and_audit_parity(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "out_parity"
    state_file = tmp_path / "state_parity.json"
    res = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "all",
            "--dry-run",
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ],
        cwd=stage,
    )
    assert res.returncode == 0, res.stderr
    state_raw = state_file.read_text(encoding="utf-8")
    assert "2026-11-23" in state_raw
    payloads = extract_http_payloads(out_dir)
    channels = {payload_channel(p) for p in payloads}
    assert {"wp", "ig", "fb"} <= channels
    audit = load_audit_entries(out_dir)
    assert len(audit) >= 3, f"Expected >=3 audit entries, got {len(audit)}"


def test_t3_06_weekly_report_connects_metrics_to_studio_funnel(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "out_kpi"
    res = run_cli(
        [
            "weekly-report",
            "--metrics",
            "data/sample_metrics.json",
            "--date",
            "2026-11-30",
            "--out-dir",
            str(out_dir),
            "--dry-run",
        ],
        cwd=stage,
    )
    assert res.returncode == 0, res.stderr
    md_files = collect_outbox_artifacts(out_dir)["md"]
    assert md_files
    combined = "\n".join(assert_clean_spanish_utf8(p) for p in md_files)
    missing = semantic_groups_present(
        combined,
        {
            "sends_reach": [r"sends|envios|compartidos", r"reach|alcance"],
            "saves": [r"saves|guardados"],
            "dm": [r"dm|mensajes"],
            "bookings": [r"reserv|primera\s+rodada|clase\s+muestra"],
            "show_up": [r"show[- ]?up|asistencia"],
            "wp": [r"wp|wordpress|organico|whatsapp"],
        },
    )
    assert not missing, f"KPI scorecard missing funnel metrics: {missing}"


def test_t3_07_docs03_and_readme_1to1_match_files_and_cli_help(
    workspace_root: Path,
) -> None:
    doc03_path = workspace_root / "docs/03_estrategia_automatizaciones_agente.md"
    readme_path = workspace_root / "README.md"
    doc03 = assert_clean_spanish_utf8(doc03_path)
    readme = assert_clean_spanish_utf8(readme_path)
    doc03_refs = extract_static_repo_refs(doc03)
    readme_refs = extract_static_repo_refs(readme)
    assert len(set(doc03_refs) | set(readme_refs)) >= 8
    missing = sorted(
        {
            r
            for r in doc03_refs
            if not repo_ref_exists(r, workspace_root=workspace_root, doc_path=doc03_path)
        }
        | {
            r
            for r in readme_refs
            if not repo_ref_exists(r, workspace_root=workspace_root, doc_path=readme_path)
        }
    )
    assert not missing, f"Broken static refs: {missing}"

    help_res = run_cli(["--help"], cwd=workspace_root)
    assert help_res.returncode == 0
    help_out = help_res.stdout + "\n" + help_res.stderr
    for cmd in CLI_SUBCOMMANDS:
        assert cmd in help_out and cmd in doc03 and cmd in readme
    valid_cmds = parse_cli_help_subcommands(help_out)
    documented_cmds = extract_documented_cli_subcommands(doc03) | extract_documented_cli_subcommands(readme)
    ghost_cmds = sorted(documented_cmds - valid_cmds)
    assert not ghost_cmds, f"Ghost CLI subcommands documented: {ghost_cmds}"


def test_t3_08_neubox_wp_docs_align_with_channels_and_live_guards(
    tmp_path: Path, workspace_root: Path
) -> None:
    doc04 = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    validate_f4_wp_hardening(doc04)
    validate_f4_meta_and_env(doc04)

    channels_text = (workspace_root / "config/channels.example.json").read_text(
        encoding="utf-8"
    )
    channels = json.loads(channels_text)
    wp_url = str(
        channels.get("wp_base_url")
        or (channels.get("wordpress") or {}).get("base_url")
        or ""
    )
    assert wp_url.startswith("https://"), f"Expected HTTPS wp_base_url, got {wp_url!r}"
    assert "ALLOW_LIVE_PUBLISH" in channels_text

    stage = stage_workspace(tmp_path, source_root=workspace_root)
    res_live = run_cli(
        [
            "run-cycle",
            "--live",
            "--date",
            "2026-11-23",
            "--out-dir",
            str(tmp_path / "live_out"),
            "--state-file",
            str(tmp_path / "live_state.json"),
        ],
        cwd=stage,
    )
    assert res_live.returncode != 0


def test_t3_09_14_day_simulation_spans_two_weeks_and_two_kpi_cycles(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "sim_14d"
    res = run_cli(
        [
            "simulate",
            "--start-date",
            "2026-11-23",
            "--days",
            "14",
            "--out-dir",
            str(out_dir),
        ],
        cwd=stage,
    )
    assert res.returncode == 0, res.stderr
    payloads = extract_http_payloads(out_dir)
    ig_count = sum(1 for p in payloads if payload_channel(p) == "ig")
    fb_count = sum(1 for p in payloads if payload_channel(p) == "fb")
    wp_posts = [p for p in payloads if "/wp-json/wp/v2/posts" in payload_text(p)]
    assert ig_count >= 14, f"Expected >=14 IG payloads in 14d, got {ig_count}"
    assert fb_count >= 14, f"Expected >=14 FB payloads in 14d, got {fb_count}"
    assert 4 <= len(wp_posts) <= 7, f"Expected 4-7 WP posts in 14d, got {len(wp_posts)}"

    artifacts = collect_outbox_artifacts(out_dir)
    assert len(artifacts["md"]) >= 2, "Expected Markdown artifacts in 14d sim"
    kpi_mds = [
        p
        for p in artifacts["md"]
        if p.name.lower() != "simulation_summary.md"
        and (
            "kpi" in p.name.lower()
            or "reporte" in p.name.lower()
            or "reporte semanal" in normalize_es(p.read_text(encoding="utf-8", errors="replace"))
        )
    ]
    assert len(kpi_mds) == 2, (
        f"Expected 2 weekly KPI scorecards in 14d sim, got {[p.name for p in kpi_mds]}"
    )
    for kpi_path in kpi_mds:
        kpi_txt = assert_clean_spanish_utf8(kpi_path)
        norm_kpi = normalize_es(kpi_txt)
        assert "sends" in norm_kpi and "reach" in norm_kpi
        assert "show-up" in norm_kpi or "show up" in norm_kpi or "asistencia" in norm_kpi
    summary_text = "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for k in ("md", "json")
        for p in artifacts[k]
    )
    assert "kpi" in normalize_es(summary_text) or "semanal" in normalize_es(summary_text)
    assert not scan_placeholders(
        summary_text, allow_template_vars=False, allow_change_me=False
    )


def test_t3_10_custom_out_dir_and_state_file_never_touch_repo_root(
    tmp_path: Path, workspace_root: Path
) -> None:
    before = _snapshot_tree(workspace_root)
    stage = stage_workspace(tmp_path, source_root=workspace_root)

    assert run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=stage).returncode == 0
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
                str(tmp_path / "iso_out"),
                "--state-file",
                str(tmp_path / "iso_state.json"),
            ],
            cwd=stage,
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
                str(tmp_path / "iso_kpi"),
            ],
            cwd=stage,
        ).returncode
        == 0
    )

    after = _snapshot_tree(workspace_root)
    assert after == before, f"Real workspace mutated: {after ^ before}"


def test_t3_11_channel_subset_then_all_preserves_idempotency(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "subset_out"
    state_file = tmp_path / "subset_state.json"

    for ch in ("wp", "ig", "fb"):
        r = run_cli(
            [
                "run-cycle",
                "--date",
                "2026-11-23",
                "--channel",
                ch,
                "--dry-run",
                "--out-dir",
                str(out_dir),
                "--state-file",
                str(state_file),
            ],
            cwd=stage,
        )
        assert r.returncode == 0, f"--channel {ch} failed: {r.stderr}"

    count_after_subsets = len(extract_http_payloads(out_dir))
    assert count_after_subsets >= 3

    r_all = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "all",
            "--dry-run",
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ],
        cwd=stage,
    )
    assert r_all.returncode == 0, r_all.stderr
    count_after_all = len(extract_http_payloads(out_dir))
    assert count_after_all == count_after_subsets, (
        f"--channel all re-emitted already completed slots: {count_after_subsets} -> {count_after_all}"
    )


def test_t3_12_full_spanish_and_zero_stub_hygiene_docs_plus_outputs(
    tmp_path: Path, workspace_root: Path
) -> None:
    for rel in CORE_DOC_PATHS:
        text = assert_clean_spanish_utf8(workspace_root / rel)
        assert is_natural_spanish(text), f"Not Spanish: {rel}"
        assert not find_unresolved_placeholders(
            text, allow_backtick_template_meta=True
        ), f"Placeholders in {rel}"

    for rel in EXPECTED_TEMPLATE_PATHS:
        p = workspace_root / rel
        if p.suffix == ".svg":
            assert_valid_svg(p, allow_template_vars=True)
        else:
            t = assert_clean_spanish_utf8(p)
            assert is_natural_spanish(t, min_spanish_tokens=5), f"Not Spanish: {rel}"
            assert not scan_placeholders(
                t, allow_template_vars=True, allow_change_me=False
            ), f"Stub in {rel}"

    stage = stage_workspace(tmp_path, source_root=workspace_root)
    sim_out = tmp_path / "sim_hygiene"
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
    sim_artifacts = collect_outbox_artifacts(sim_out)
    for req_ext in ("md", "json", "svg", "jsonl"):
        assert len(sim_artifacts[req_ext]) >= 1, (
            f"Expected >=1 .{req_ext} artifact in {sim_out}"
        )
    checked_artifacts = 0
    for ext in ("md", "html", "svg", "json", "jsonl"):
        for artifact in sim_artifacts[ext]:
            txt = assert_clean_spanish_utf8(artifact)
            assert not scan_placeholders(
                txt, allow_template_vars=False, allow_change_me=False
            ), f"Placeholder leak in {artifact}"
            checked_artifacts += 1
    assert checked_artifacts >= 4, (
        f"Expected >=4 simulated artifacts, got {checked_artifacts}"
    )
    assert not scan_secrets(workspace_root)
    assert not scan_secrets(
        sim_out, ignore_dirs={".git", "__pycache__", ".pytest_cache"}
    )
