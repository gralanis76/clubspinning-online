from __future__ import annotations

import ast
import datetime as dt
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from tests_e2e.conftest import (
    CLI_SUBCOMMANDS,
    CORE_DOC_PATHS,
    EXPECTED_AUTOMATION_MODULES,
    EXPECTED_TEMPLATE_PATHS,
    REQUIRED_ENV_VARS,
    STDLIB_ONLY_FORBIDDEN_IMPORTS,
    assert_clean_spanish_utf8,
    assert_valid_svg,
    build_clean_env,
    collect_outbox_artifacts,
    extract_documented_cli_subcommands,
    extract_http_payloads,
    extract_markdown_links,
    extract_static_repo_refs,
    find_unresolved_placeholders,
    is_natural_spanish,
    load_audit_entries,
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
    validate_doc_substance,
    validate_f1_kpis_and_guardrails,
    validate_f1_local_discoverability,
    validate_f1_physical_ctas_and_dm_funnel,
    validate_f1_pillars_and_cadence,
    validate_f1_structure_and_hygiene,
    validate_f2_comparative_matrix,
    validate_f2_conversion_rationale,
    validate_f2_neubox_limits,
    validate_f2_structure_and_target,
    validate_f2_verdict,
    validate_f3_cadence_2_to_3_days,
    validate_f3_clusters_faq_cta,
    validate_f3_flywheel,
    validate_f3_multiformat,
    validate_f3_og_https_bridge,
    validate_f4_meta_and_env,
    validate_f4_neubox_cpanel_ssl_php,
    validate_f4_structure_and_hygiene,
    validate_f4_windows_execution,
    validate_f4_wp_hardening,
    validate_f9_cadence_sync,
    validate_f9_rubric3_columns,
)


# ===========================================================================
# F1 — Plan Maestro Orgánico FB e IG (Estudio Físico) [5 tests]
# ===========================================================================


def test_t1_f1_01_doc01_exists_spanish_and_zero_placeholders(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/01_plan_crecimiento_fb_ig.md"
    )
    validate_f1_structure_and_hygiene(text)


def test_t1_f1_02_doc01_local_discoverability_and_hyperlocal_seo(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/01_plan_crecimiento_fb_ig.md"
    )
    validate_f1_local_discoverability(text)


def test_t1_f1_03_doc01_multi_pillar_strategy_and_weekly_cadence(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/01_plan_crecimiento_fb_ig.md"
    )
    validate_f1_pillars_and_cadence(text)


def test_t1_f1_04_doc01_physical_studio_ctas_and_dm_funnel(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/01_plan_crecimiento_fb_ig.md"
    )
    validate_f1_physical_ctas_and_dm_funnel(text)


def test_t1_f1_05_doc01_organic_kpis_and_guardrails(workspace_root: Path) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/01_plan_crecimiento_fb_ig.md"
    )
    validate_f1_kpis_and_guardrails(text)


# ===========================================================================
# F2 — Evaluación Objetiva WordPress (clubspinning.online en Neubox) [5 tests]
# ===========================================================================


def test_t1_f2_01_doc02_exists_spanish_and_targets_clubspinning_neubox(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f2_structure_and_target(text)


def test_t1_f2_02_doc02_objective_comparative_matrix(workspace_root: Path) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f2_comparative_matrix(text)


def test_t1_f2_03_doc02_clear_verdict_and_conditions(workspace_root: Path) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f2_verdict(text)


def test_t1_f2_04_doc02_neubox_reseller_limits_and_tradeoffs(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f2_neubox_limits(text)


def test_t1_f2_05_doc02_traffic_to_physical_studio_conversion(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f2_conversion_rationale(text)


# ===========================================================================
# F3 — Estrategia Editorial 2-3 Días, Formatos y Flywheel [5 tests]
# ===========================================================================


def test_t1_f3_01_doc02_explicit_2_to_3_day_wp_cadence(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f3_cadence_2_to_3_days(text)


def test_t1_f3_02_doc02_multiformat_articles_infographics_videos(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f3_multiformat(text)


def test_t1_f3_03_doc02_seo_clusters_faq_schema_and_cta(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f3_clusters_faq_cta(text)


def test_t1_f3_04_doc02_bidirectional_blog_social_flywheel(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f3_flywheel(text)


def test_t1_f3_05_doc02_open_graph_and_https_media_bridge(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f3_og_https_bridge(text)


# ===========================================================================
# F4 — Guía Práctica Despliegue Neubox + Conexión Meta/Agente [5 tests]
# ===========================================================================


def test_t1_f4_01_doc04_exists_spanish_no_stubs_no_secrets(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    validate_f4_structure_and_hygiene(text)


def test_t1_f4_02_doc04_neubox_whm_cpanel_autossl_php82_sodium(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    validate_f4_neubox_cpanel_ssl_php(text)


def test_t1_f4_03_doc04_wp_rest_hardening_htaccess_cron_modsec_smtp(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    validate_f4_wp_hardening(text)


def test_t1_f4_04_doc04_meta_system_user_app_passwords_and_env(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    validate_f4_meta_and_env(text)


def test_t1_f4_05_doc04_windows_quoted_paths_and_task_scheduler(
    workspace_root: Path,
) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    validate_f4_windows_execution(text)


# ===========================================================================
# F5 — Configuración Externalizada e Higiene de Secretos [6 tests]
# ===========================================================================


def test_t1_f5_01_required_config_and_meta_files_exist(
    workspace_root: Path,
) -> None:
    required = [
        ".gitignore",
        ".env.example",
        "pyproject.toml",
        "config/studio.example.json",
        "config/cadence.json",
        "config/channels.example.json",
    ]
    for rel in required:
        p = workspace_root / rel
        assert p.is_file() and p.stat().st_size > 0, f"Missing or empty: {rel}"


def test_t1_f5_02_gitignore_excludes_sensitive_and_runtime_artifacts(
    workspace_root: Path,
) -> None:
    gitignore = (workspace_root / ".gitignore").read_text(encoding="utf-8")
    for pattern in (".env", "outbox", "state", "__pycache__", ".pytest_cache", "*.local.json"):
        assert pattern in gitignore, f".gitignore missing exclusion for {pattern!r}"


def test_t1_f5_03_pyproject_toml_valid_and_stdlib_only(
    workspace_root: Path,
) -> None:
    raw = (workspace_root / "pyproject.toml").read_text(encoding="utf-8")
    parsed = tomllib.loads(raw)
    assert "project" in parsed, "pyproject.toml missing [project] table"
    requires_py = str(parsed["project"].get("requires-python", ""))
    assert "3.13" in requires_py or "3." in requires_py, (
        f"Unexpected requires-python: {requires_py!r}"
    )
    deps = [str(d).lower() for d in parsed["project"].get("dependencies", [])]
    for forbidden in STDLIB_ONLY_FORBIDDEN_IMPORTS:
        assert not any(forbidden in d for d in deps), (
            f"Forbidden unavailable runtime dep in pyproject.toml: {forbidden}"
        )


def test_t1_f5_04_studio_example_schema_and_local_identity(
    workspace_root: Path,
) -> None:
    studio_path = workspace_root / "config/studio.example.json"
    raw = assert_clean_spanish_utf8(studio_path)
    data = json.loads(raw)
    required_keys = (
        "nombre",
        "ciudad",
        "colonia",
        "direccion",
        "url_reservas",
        "whatsapp_e164",
        "utm_defaults",
        "hashtags_locales",
        "palabras_clave_dm",
    )
    for key in required_keys:
        assert key in data and data[key], f"Missing/empty key {key!r} in studio.example.json"
    has_horarios = (
        (isinstance(data.get("horarios"), dict) and bool(data["horarios"]))
        or (isinstance(data.get("horario"), str) and bool(data["horario"].strip()))
    )
    assert has_horarios, "Missing/empty 'horarios' or 'horario' in studio.example.json"
    assert not scan_secrets(studio_path), "Secret pattern detected in studio.example.json"


def test_t1_f5_05_channels_and_env_example_indirection_parity(
    workspace_root: Path,
) -> None:
    channels_path = workspace_root / "config/channels.example.json"
    channels_raw = channels_path.read_text(encoding="utf-8")
    channels = json.loads(channels_raw)
    wp_url = str(
        channels.get("wp_base_url")
        or (channels.get("wordpress") or {}).get("base_url")
        or ""
    )
    assert wp_url.startswith("https://") and "clubspinning.online" in wp_url, (
        f"Invalid wp_base_url: {wp_url!r}"
    )
    graph_ver = str(
        channels.get("meta_graph_api_version")
        or (channels.get("meta") or {}).get("graph_api_version")
        or ""
    )
    assert re.match(r"^v2\d+\.\d+$", graph_ver), (
        f"Unexpected meta_graph_api_version: {graph_ver!r}"
    )
    env_text = (workspace_root / ".env.example").read_text(encoding="utf-8")
    for var in REQUIRED_ENV_VARS:
        assert var in channels_raw, f"{var} not referenced in channels.example.json"
        assert re.search(rf"^\s*{re.escape(var)}\s*=", env_text, re.MULTILINE), (
            f"{var} missing from .env.example"
        )
    assert not scan_secrets(channels_path)
    assert not scan_secrets(workspace_root / ".env.example")


def test_t1_f5_06_workspace_zero_embedded_secrets_and_no_ps1(
    workspace_root: Path,
) -> None:
    findings = scan_secrets(workspace_root)
    assert not findings, f"Embedded secrets found: {findings}"
    ps1_files = list(workspace_root.rglob("*.ps1"))
    assert not ps1_files, f"Disallowed .ps1 scripts found: {ps1_files}"


# ===========================================================================
# F6 — Banco de Temas, Métricas Semilla y Plantillas de Producción [6 tests]
# ===========================================================================


def _extract_backlog_items(backlog_data: Any) -> list[dict[str, Any]]:
    if isinstance(backlog_data, list):
        return [x for x in backlog_data if isinstance(x, dict)]
    if isinstance(backlog_data, dict):
        for key in ("topics", "items", "backlog", "queue", "posts", "entries"):
            val = backlog_data.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
    return []


def test_t1_f6_01_topic_backlog_valid_json_and_spanish_queue(
    workspace_root: Path,
) -> None:
    raw = assert_clean_spanish_utf8(workspace_root / "data/topic_backlog.json")
    data = json.loads(raw)
    items = _extract_backlog_items(data)
    assert len(items) >= 6, f"topic_backlog.json needs >=6 items, got {len(items)}"
    serialized = json.dumps(items, ensure_ascii=False)
    assert is_natural_spanish(serialized, min_spanish_tokens=6)
    stubs = scan_placeholders(serialized, allow_template_vars=False, allow_change_me=False)
    assert not stubs, f"Stubs in topic_backlog.json: {stubs}"


def test_t1_f6_02_sample_metrics_valid_json_and_kpi_fields(
    workspace_root: Path,
) -> None:
    raw = assert_clean_spanish_utf8(workspace_root / "data/sample_metrics.json")
    data = json.loads(raw)
    serialized = normalize_es(json.dumps(data, ensure_ascii=False))
    missing = semantic_groups_present(
        serialized,
        {
            "reach": [r"reach|alcance"],
            "sends": [r"sends|envios|compartidos"],
            "saves": [r"saves|guardados"],
            "dm_inquiries": [r"dm|mensaje|consultas"],
            "bookings": [r"reserv|book|clase|rodada"],
            "show_up": [r"show[-_ ]?up|asistencia"],
            "wp_organic": [r"wp|wordpress|organico|sesiones|whatsapp"],
        },
    )
    assert not missing, f"sample_metrics.json missing KPI dimensions: {missing}"


def test_t1_f6_03_wordpress_templates_and_valid_svg(workspace_root: Path) -> None:
    for rel in (
        "templates/wordpress/articulo_educativo.md",
        "templates/wordpress/post_infografia.md",
        "templates/wordpress/post_video.md",
    ):
        text = assert_clean_spanish_utf8(workspace_root / rel)
        assert is_natural_spanish(text, min_spanish_tokens=6), f"Not Spanish: {rel}"
        stubs = scan_placeholders(text, allow_template_vars=True, allow_change_me=False)
        assert not stubs, f"Stubs in {rel}: {stubs}"
    assert_valid_svg(
        workspace_root / "templates/wordpress/infografia_base.svg",
        allow_template_vars=True,
    )


def test_t1_f6_04_instagram_templates_complete_spanish_local(
    workspace_root: Path,
) -> None:
    for rel in (
        "templates/instagram/reel_script.md",
        "templates/instagram/carousel_slides.md",
        "templates/instagram/stories_diarias.md",
        "templates/instagram/caption_local.md",
    ):
        text = assert_clean_spanish_utf8(workspace_root / rel)
        assert is_natural_spanish(text, min_spanish_tokens=5), f"Not Spanish: {rel}"
        stubs = scan_placeholders(text, allow_template_vars=True, allow_change_me=False)
        assert not stubs, f"Stubs in {rel}: {stubs}"
    combined = "\n".join(
        (workspace_root / r).read_text(encoding="utf-8")
        for r in EXPECTED_TEMPLATE_PATHS
        if r.startswith("templates/instagram/")
    )
    missing = semantic_groups_present(
        combined,
        {
            "spinning": [r"spinning|rodada|bici"],
            "physical_cta": [r"clase\s+(?:muestra|de\s+prueba)|reserv|dm|estudio"],
        },
    )
    assert not missing, f"Instagram templates missing studio/CTA cues: {missing}"


def test_t1_f6_05_facebook_and_prompt_templates_complete(
    workspace_root: Path,
) -> None:
    fb_and_prompt = [
        rel
        for rel in EXPECTED_TEMPLATE_PATHS
        if rel.startswith(("templates/facebook/", "templates/prompts/"))
    ]
    assert len(fb_and_prompt) == 7, (
        f"Expected 7 FB+prompt templates, got {len(fb_and_prompt)}"
    )
    for rel in fb_and_prompt:
        text = assert_clean_spanish_utf8(workspace_root / rel)
        assert is_natural_spanish(text, min_spanish_tokens=5), f"Not Spanish: {rel}"
        stubs = scan_placeholders(text, allow_template_vars=True, allow_change_me=False)
        assert not stubs, f"Stubs in {rel}: {stubs}"


def test_t1_f6_06_cadence_json_defines_2_to_3_day_wp_and_daily_social(
    workspace_root: Path,
) -> None:
    cadence = json.loads(
        (workspace_root / "config/cadence.json").read_text(encoding="utf-8")
    )
    wp_cfg = cadence.get("wordpress") if isinstance(cadence.get("wordpress"), dict) else {}
    min_days = (
        cadence.get("wp_min_interval_days")
        if "wp_min_interval_days" in cadence
        else wp_cfg.get("wp_min_interval_days")
    )
    max_days = (
        cadence.get("wp_max_interval_days")
        if "wp_max_interval_days" in cadence
        else wp_cfg.get("wp_max_interval_days")
    )
    assert min_days == 2
    assert max_days == 3
    serialized = normalize_es(json.dumps(cadence, ensure_ascii=False))
    assert "ig" in serialized or "instagram" in serialized
    assert "fb" in serialized or "facebook" in serialized
    assert "kpi" in serialized or "weekly" in serialized or "semanal" in serialized


# ===========================================================================
# F7 — Motor de Cadencia Idempotente y Generador de Entregables [6 tests]
# ===========================================================================


def test_t1_f7_01_run_cycle_enforces_2_to_3_day_wp_and_daily_social(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    state_file = tmp_path / "state_out" / "cadence_state.json"
    start = dt.date(2026, 11, 23)  # Monday
    wp_days: list[int] = []
    for offset in range(4):
        day_str = (start + dt.timedelta(days=offset)).isoformat()
        day_out = tmp_path / "daily_out" / f"day_{offset}"
        res = run_cli(
            [
                "run-cycle",
                "--date",
                day_str,
                "--channel",
                "all",
                "--dry-run",
                "--out-dir",
                str(day_out),
                "--state-file",
                str(state_file),
            ],
            cwd=stage,
        )
        assert res.returncode == 0, f"Day {day_str} failed: {res.stderr}\n{res.stdout}"
        payloads = extract_http_payloads(day_out)
        channels = {payload_channel(p) for p in payloads}
        assert "ig" in channels, f"Day {day_str} missing IG payload"
        assert "fb" in channels, f"Day {day_str} missing FB payload"
        if "wp" in channels:
            wp_days.append(offset)

    assert len(wp_days) == 2, f"Expected 2 WP publishes across 4 days, got days={wp_days}"
    delta = wp_days[1] - wp_days[0]
    assert 2 <= delta <= 3, f"WP interval must be 2-3 days, got delta={delta} ({wp_days})"


def test_t1_f7_02_rendered_deliverables_zero_unrendered_tokens(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "outbox_clean"
    state_file = tmp_path / "state" / "cadence_state.json"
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
    assert res.returncode == 0, f"run-cycle failed: {res.stderr}"
    artifacts = collect_outbox_artifacts(out_dir)
    for required_ext in ("md", "json", "svg", "jsonl"):
        assert len(artifacts[required_ext]) >= 1, (
            f"Expected >=1 .{required_ext} artifact in {out_dir}"
        )
    checked = 0
    for ext in ("md", "html", "svg", "json", "jsonl"):
        for path in artifacts[ext]:
            content = assert_clean_spanish_utf8(path)
            leaks = scan_placeholders(
                content, allow_template_vars=False, allow_change_me=False
            )
            assert not leaks, f"Leaked placeholder/token in {path}: {leaks}"
            checked += 1
    assert checked >= 4, f"Expected >=4 generated deliverables, found {checked}"


def test_t1_f7_03_rendered_copy_includes_utm_and_physical_studio_cta(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "outbox_utm"
    state_file = tmp_path / "state" / "cadence_state.json"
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
    artifacts = collect_outbox_artifacts(out_dir)
    combined = "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for group in ("md", "html", "json")
        for p in artifacts[group]
    )
    assert "utm_source=" in combined or "utm_campaign=" in combined, (
        "Generated outputs missing UTM query parameters"
    )
    missing = semantic_groups_present(
        combined,
        {
            "studio_cta": [
                r"clase\s+(?:muestra|de\s+prueba)|primera\s+rodada|reserv|whatsapp|dm|estudio"
            ]
        },
    )
    assert not missing, f"Generated copy missing physical studio CTA: {missing}"


def test_t1_f7_04_same_day_run_cycle_idempotency(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "outbox_idem"
    state_file = tmp_path / "state" / "cadence_state.json"
    args = [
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
    ]
    r1 = run_cli(args, cwd=stage)
    assert r1.returncode == 0, r1.stderr
    before_files = {
        p for k, lst in collect_outbox_artifacts(out_dir).items() if k != "jsonl" for p in lst
    }
    before_payloads = len(extract_http_payloads(out_dir))
    assert before_payloads >= 2

    r2 = run_cli(args, cwd=stage)
    assert r2.returncode == 0, r2.stderr
    after_files = {
        p for k, lst in collect_outbox_artifacts(out_dir).items() if k != "jsonl" for p in lst
    }
    after_payloads = len(extract_http_payloads(out_dir))
    assert after_files == before_files, (
        f"Duplicate files created on repeat run: {after_files - before_files}"
    )
    assert after_payloads == before_payloads, (
        f"Duplicate HTTP payloads emitted on repeat run: {before_payloads} -> {after_payloads}"
    )


def test_t1_f7_05_state_file_persists_valid_json_no_stray_temps(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "outbox_state"
    state_dir = tmp_path / "state_atomic"
    state_file = state_dir / "cadence_state.json"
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
    assert state_file.is_file()
    state_data = json.loads(state_file.read_text(encoding="utf-8"))
    assert isinstance(state_data, dict) and state_data
    assert "2026-11-23" in json.dumps(state_data)
    stray = [
        p for p in state_dir.iterdir() if p.suffix in {".tmp", ".part", ".bak"}
    ]
    assert not stray, f"Stray temp files left in state dir: {stray}"


def test_t1_f7_06_generated_social_payloads_obey_platform_limits(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "outbox_limits"
    state_file = tmp_path / "state" / "cadence_state.json"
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
    assert payloads, "No simulated HTTP payloads extracted"

    ig_checked = 0
    wp_posts_checked = 0
    fb_checked = 0
    for rec in payloads:
        ch = payload_channel(rec)
        body = payload_body_dict(rec)
        target_url = str(
            rec.get("url") or rec.get("endpoint") or rec.get("target_url") or ""
        )
        if ch == "ig":
            caption = str(body.get("caption", ""))
            assert len(caption) <= 2200, f"IG caption > 2200 chars: {len(caption)}"
            hashtags = re.findall(r"#\w+", caption)
            mentions = re.findall(r"@\w+", caption)
            assert len(hashtags) <= 30, f"IG hashtags > 30: {len(hashtags)}"
            assert len(mentions) <= 20, f"IG mentions > 20: {len(mentions)}"
            children = body.get("children")
            if isinstance(children, list):
                assert 2 <= len(children) <= 10, f"IG carousel children={len(children)}"
            elif isinstance(children, str) and children.strip():
                child_items = [c.strip() for c in children.split(",") if c.strip()]
                assert 2 <= len(child_items) <= 10, (
                    f"IG carousel CSV children={len(child_items)}"
                )
            media_type = str(body.get("media_type", "")).upper()
            if media_type in {"REELS", "STORIES"}:
                assert "alt_text" not in body, f"alt_text forbidden on {media_type}"
            assert "scheduled_publish_time" not in body, (
                "IG does not support native scheduled_publish_time"
            )
            ig_checked += 1
        elif ch == "wp" and (
            "/wp-json/wp/v2/posts" in target_url
            or (not target_url and "/wp-json/wp/v2/posts" in payload_text(rec))
        ):
            assert target_url.startswith("https://"), (
                f"WP endpoint must start with https://, got {target_url!r}"
            )
            assert "clubspinning.online" in target_url, (
                f"WP endpoint unexpected domain: {target_url!r}"
            )
            assert body.get("status") == "draft", (
                f"Default WP post status should be 'draft', got {body.get('status')!r}"
            )
            wp_posts_checked += 1
        elif ch == "fb":
            if target_url:
                assert target_url.startswith("https://"), (
                    f"FB endpoint must use HTTPS, got {target_url!r}"
                )
            fb_checked += 1

    assert ig_checked >= 1, "Expected >=1 IG payload verified"
    assert wp_posts_checked >= 1, "Expected >=1 WP /wp-json/wp/v2/posts payload verified"
    assert fb_checked >= 1, "Expected >=1 FB payload verified"


# ===========================================================================
# F8 — Publicadores Dry-Run / Live Guarded, Reportero KPI y CLI [6 tests]
# ===========================================================================


def test_t1_f8_01_cli_validate_exits_zero_on_clean_stage(
    staged_workspace: Path,
) -> None:
    res = run_cli(
        ["validate", "--config-dir", "config", "--strict-secrets"],
        cwd=staged_workspace,
    )
    assert res.returncode == 0, f"validate failed: {res.stderr}\n{res.stdout}"
    assert "Traceback" not in res.stderr


def test_t1_f8_02_run_cycle_defaults_to_dry_run_and_writes_payloads_and_audit(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "outbox_default_dry"
    state_file = tmp_path / "state" / "cadence_state.json"
    res = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "all",
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ],
        cwd=stage,
    )
    assert res.returncode == 0, res.stderr
    payloads = extract_http_payloads(out_dir)
    assert payloads, "Default run-cycle did not emit simulated HTTP payloads"
    audit = load_audit_entries(out_dir)
    assert audit, "Default run-cycle did not write audit JSONL entries"
    assert not scan_secrets(
        out_dir, ignore_dirs={".git", "__pycache__", ".pytest_cache"}
    ), "Secrets found in outbox"


def test_t1_f8_03_run_cycle_channel_isolation_wp_ig_fb(
    tmp_path: Path, workspace_root: Path
) -> None:
    for target_ch in ("wp", "ig", "fb"):
        sub_tmp = tmp_path / f"iso_{target_ch}"
        sub_tmp.mkdir()
        stage = stage_workspace(sub_tmp, source_root=workspace_root)
        out_dir = sub_tmp / "outbox"
        state_file = sub_tmp / "state.json"
        res = run_cli(
            [
                "run-cycle",
                "--date",
                "2026-11-23",
                "--channel",
                target_ch,
                "--dry-run",
                "--out-dir",
                str(out_dir),
                "--state-file",
                str(state_file),
            ],
            cwd=stage,
        )
        assert res.returncode == 0, f"--channel {target_ch} failed: {res.stderr}"
        payloads = extract_http_payloads(out_dir)
        assert payloads, f"No payloads emitted for --channel {target_ch}"
        channels = {payload_channel(p) for p in payloads if payload_channel(p)}
        assert channels == {target_ch}, (
            f"Channel leak for {target_ch}: emitted {channels}"
        )


def test_t1_f8_04_simulate_7_days_isolated_produces_summary(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "sim_7d"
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
    assert not (stage / "state").exists(), "simulate must not mutate stage/state/"
    artifacts = collect_outbox_artifacts(out_dir)
    assert artifacts["json"] or artifacts["md"], "simulate produced no summary"
    payloads = extract_http_payloads(out_dir)
    wp_files = {
        p.get("_source_file") for p in payloads if payload_channel(p) == "wp"
    }
    ig_count = sum(1 for p in payloads if payload_channel(p) == "ig")
    fb_count = sum(1 for p in payloads if payload_channel(p) == "fb")
    assert ig_count >= 7, f"Expected >=7 IG actions in 7d simulation, got {ig_count}"
    assert fb_count >= 7, f"Expected >=7 FB actions in 7d simulation, got {fb_count}"
    assert 2 <= len(wp_files) <= 4 or len(
        [p for p in payloads if "/wp-json/wp/v2/posts" in payload_text(p)]
    ) in range(2, 5)


def test_t1_f8_05_weekly_report_generates_spanish_kpi_scorecard(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    out_dir = tmp_path / "kpi_out"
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
    assert md_files, "weekly-report did not emit a Markdown scorecard"
    combined = "\n".join(assert_clean_spanish_utf8(p) for p in md_files)
    assert is_natural_spanish(combined, min_spanish_tokens=5)
    assert not scan_placeholders(
        combined, allow_template_vars=False, allow_change_me=False
    )
    missing = semantic_groups_present(
        combined,
        {
            "sends_reach": [r"sends|envios|compartidos", r"reach|alcance"],
            "saves_reach": [r"saves|guardados"],
            "dm_inquiries": [r"dm|mensajes|consultas"],
            "bookings": [r"reserv|primera\s+rodada|clase\s+muestra"],
            "show_up": [r"show[- ]?up|asistencia"],
            "wp_conversion": [r"wordpress|wp|organico|whatsapp"],
        },
    )
    assert not missing, f"weekly-report missing KPI sections: {missing}"


def test_t1_f8_06_unit_test_suite_passes(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(tmp_path, source_root=workspace_root)
    tests_dir = stage / "tests"
    assert tests_dir.is_dir() and list(tests_dir.glob("test_*.py")), (
        "M2 unit test suite tests/test_*.py missing"
    )
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q"],
        cwd=str(stage),
        env=build_clean_env(stage),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
    )
    assert proc.returncode == 0, f"Unit tests failed:\n{proc.stdout}\n{proc.stderr}"


# ===========================================================================
# F9 — Trazabilidad 1:1 Estrategia-Automatización y README Raíz [7 tests]
# ===========================================================================


def test_t1_f9_01_doc03_and_readme_exist_spanish_no_stubs_no_secrets(
    workspace_root: Path,
) -> None:
    for rel in ("docs/03_estrategia_automatizaciones_agente.md", "README.md"):
        text = assert_clean_spanish_utf8(workspace_root / rel)
        validate_doc_substance(
            text,
            rel,
            min_lines=15,
            min_words=120,
            min_headings=2,
            min_heading_levels=1,
        )
        assert is_natural_spanish(text), f"{rel} not natural Spanish prose"
        placeholders = find_unresolved_placeholders(
            text, allow_backtick_template_meta=True
        )
        assert not placeholders, f"{rel} has unresolved placeholders: {placeholders}"
        assert not scan_secrets(text), f"{rel} has secret-like pattern"


def test_t1_f9_02_doc03_defines_all_rubric3_columns(workspace_root: Path) -> None:
    text = assert_clean_spanish_utf8(
        workspace_root / "docs/03_estrategia_automatizaciones_agente.md"
    )
    validate_f9_rubric3_columns(text)


def test_t1_f9_03_doc03_and_readme_static_repo_refs_exist_on_disk(
    workspace_root: Path,
) -> None:
    doc03_path = workspace_root / "docs/03_estrategia_automatizaciones_agente.md"
    readme_path = workspace_root / "README.md"
    doc03 = assert_clean_spanish_utf8(doc03_path)
    readme = assert_clean_spanish_utf8(readme_path)
    doc03_refs = extract_static_repo_refs(doc03)
    readme_refs = extract_static_repo_refs(readme)
    refs = sorted(set(doc03_refs) | set(readme_refs))
    assert len(refs) >= 8, f"Too few static repo refs extracted: {refs}"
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
    assert not missing, f"Ghost repo references in docs/03 or README.md: {missing}"


def test_t1_f9_04_doc_to_cli_help_traceability(workspace_root: Path) -> None:
    res = run_cli(["--help"], cwd=workspace_root)
    assert res.returncode == 0, f"cli --help failed: {res.stderr}"
    help_text = res.stdout + "\n" + res.stderr
    doc03 = assert_clean_spanish_utf8(
        workspace_root / "docs/03_estrategia_automatizaciones_agente.md"
    )
    readme = assert_clean_spanish_utf8(workspace_root / "README.md")
    for subcmd in CLI_SUBCOMMANDS:
        assert subcmd in help_text, f"Subcommand {subcmd!r} missing from cli --help"
        assert subcmd in doc03, f"Subcommand {subcmd!r} missing from docs/03"
        assert subcmd in readme, f"Subcommand {subcmd!r} missing from README.md"
    valid_cmds = parse_cli_help_subcommands(help_text)
    documented_cmds = extract_documented_cli_subcommands(doc03) | extract_documented_cli_subcommands(readme)
    ghost_cmds = sorted(documented_cmds - valid_cmds)
    assert not ghost_cmds, f"Documented CLI subcommands missing from cli --help: {ghost_cmds}"


def test_t1_f9_05_readme_links_all_core_docs_quickstart_and_pytest(
    workspace_root: Path,
) -> None:
    readme_path = workspace_root / "README.md"
    readme = assert_clean_spanish_utf8(readme_path)
    for rel in CORE_DOC_PATHS[:-1]:
        assert rel in readme, f"README.md does not reference {rel}"
    for token in ("--dry-run", ".env.example", "pytest"):
        assert token in readme, f"README.md missing quickstart token {token!r}"
    links = extract_markdown_links(readme)
    assert len(links) >= 1, "README.md should contain relative Markdown links"
    broken = [
        lnk
        for lnk in links
        if not repo_ref_exists(lnk, workspace_root=workspace_root, doc_path=readme_path)
    ]
    assert not broken, f"Broken relative Markdown links in README.md: {broken}"


def test_t1_f9_06_every_automation_module_accounted_in_doc03(
    workspace_root: Path,
) -> None:
    doc03 = assert_clean_spanish_utf8(
        workspace_root / "docs/03_estrategia_automatizaciones_agente.md"
    )
    auto_dir = workspace_root / "automation"
    assert auto_dir.is_dir(), "automation/ directory missing"
    py_modules = sorted(
        p.name for p in auto_dir.glob("*.py") if p.name != "__init__.py"
    )
    assert len(py_modules) >= 6, f"Expected >=6 modules in automation/, got {py_modules}"
    orphans = [mod for mod in py_modules if mod not in doc03]
    assert not orphans, f"Undocumented automation modules missing in docs/03: {orphans}"
    for expected in EXPECTED_AUTOMATION_MODULES:
        assert (workspace_root / expected).is_file(), f"Missing module: {expected}"


def test_t1_f9_07_doc03_cadence_consistent_with_cadence_json(
    workspace_root: Path,
) -> None:
    doc03 = assert_clean_spanish_utf8(
        workspace_root / "docs/03_estrategia_automatizaciones_agente.md"
    )
    cadence = json.loads(
        (workspace_root / "config/cadence.json").read_text(encoding="utf-8")
    )
    validate_f9_cadence_sync(doc03, cadence)


# ===========================================================================
# F10 — Integridad Suite E2E & Cobertura Transversal [5 tests]
# ===========================================================================


def _e2e_dir() -> Path:
    return Path(__file__).resolve().parent


def test_t1_f10_01_tests_e2e_file_structure_complete() -> None:
    e2e = _e2e_dir()
    required = (
        "__init__.py",
        "conftest.py",
        "test_tier1_features.py",
        "test_tier2_boundaries.py",
        "test_tier3_cross_feature.py",
        "test_tier4_scenarios.py",
    )
    for name in required:
        p = e2e / name
        assert p.is_file() and p.stat().st_size > 0, f"Missing or empty tests_e2e/{name}"


def test_t1_f10_02_tests_e2e_uses_stdlib_and_pytest_only() -> None:
    e2e = _e2e_dir()
    allowed_roots = sys.stdlib_module_names | {"pytest", "conftest", "tests_e2e", "__future__"}
    violations: list[str] = []
    py_files = sorted(e2e.glob("*.py"))
    assert len(py_files) >= 6, f"Expected >=6 Python files in tests_e2e/, got {len(py_files)}"
    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".", 1)[0]
                    if root not in allowed_roots:
                        violations.append(f"{py_file.name}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".", 1)[0]
                if root not in allowed_roots:
                    violations.append(f"{py_file.name}: from {node.module}")
    assert not violations, f"Non-stdlib or opaque-box import violation: {violations}"


def test_t1_f10_03_tests_e2e_no_raw_embedded_secrets() -> None:
    e2e = _e2e_dir()
    findings = scan_secrets(e2e, ignore_dirs={".git", "__pycache__", ".pytest_cache"})
    assert not findings, f"tests_e2e/ contains raw secret matches: {findings}"


def test_t1_f10_04_coverage_quotas_met_across_tiers() -> None:
    e2e = _e2e_dir()

    def _test_names(filename: str) -> list[str]:
        tree = ast.parse((e2e / filename).read_text(encoding="utf-8"))
        return [
            node.name
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        ]

    t1 = _test_names("test_tier1_features.py")
    t2 = _test_names("test_tier2_boundaries.py")
    t3 = _test_names("test_tier3_cross_feature.py")
    t4 = _test_names("test_tier4_scenarios.py")

    assert len(t1) >= 50, f"Tier 1 has {len(t1)} tests (<50)"
    assert len(t2) >= 50, f"Tier 2 has {len(t2)} tests (<50)"
    assert len(t3) >= 10, f"Tier 3 has {len(t3)} tests (<10)"
    assert len(t4) >= 5, f"Tier 4 has {len(t4)} tests (<5)"

    for f_num in range(1, 11):
        prefix_t1 = f"test_t1_f{f_num}_"
        prefix_t2 = f"test_t2_f{f_num}_"
        c1 = sum(1 for n in t1 if n.startswith(prefix_t1))
        c2 = sum(1 for n in t2 if n.startswith(prefix_t2))
        assert c1 >= 5, f"Tier 1 F{f_num} has {c1} tests (<5)"
        assert c2 >= 5, f"Tier 2 F{f_num} has {c2} tests (<5)"


def test_t1_f10_05_windows_spaced_and_accented_paths_work_end_to_end(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(
        tmp_path,
        folder_name="Mkt Organico Español Prueba",
        source_root=workspace_root,
    )
    out_dir = stage / "salidas con espacios" / "día 1"
    state_file = stage / "estado local" / "cadence state.json"

    r_val = run_cli(
        ["validate", "--config-dir", "config", "--strict-secrets"], cwd=stage
    )
    assert r_val.returncode == 0, f"validate failed in spaced/accented path: {r_val.stderr}"

    r_run = run_cli(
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
    assert r_run.returncode == 0, f"run-cycle failed in spaced/accented path: {r_run.stderr}"
    artifacts = collect_outbox_artifacts(out_dir)
    assert any(artifacts.values()), "No artifacts created inside spaced/accented out-dir"
