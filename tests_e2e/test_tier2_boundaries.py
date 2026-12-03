from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path
from typing import Any

import pytest

from tests_e2e.conftest import (
    assert_clean_spanish_utf8,
    build_clean_env,
    collect_outbox_artifacts,
    extract_documented_cli_subcommands,
    extract_http_payloads,
    extract_markdown_links,
    extract_static_repo_refs,
    find_unresolved_placeholders,
    load_audit_entries,
    mutate_json,
    normalize_es,
    parse_cli_help_subcommands,
    payload_body_dict,
    payload_channel,
    repo_ref_exists,
    run_cli,
    scan_placeholders,
    scan_secrets,
    stage_workspace,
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
    validate_f3_flywheel,
    validate_f3_multiformat,
    validate_f4_neubox_cpanel_ssl_php,
    validate_f4_wp_hardening,
    validate_f9_cadence_sync,
    validate_f9_rubric3_columns,
)


def _strip_words(text: str, words: list[str]) -> str:
    out = text
    for w in words:
        out = re.sub(w, " ", out, flags=re.IGNORECASE)
    return out


# ===========================================================================
# F1 Boundaries (5 tests)
# ===========================================================================


def test_t2_f1_01_rejects_unresolved_placeholders_in_doc01(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/01_plan_crecimiento_fb_ig.md"
    original = doc.read_text(encoding="utf-8")
    doc.write_text(
        original + "\n\n## Horario\n[COMPLETAR] horario de {{ciudad}}\n",
        encoding="utf-8",
    )
    mutated = doc.read_text(encoding="utf-8")
    hits = find_unresolved_placeholders(mutated)
    assert "[COMPLETAR]" in hits and "{{ciudad}}" in hits
    with pytest.raises(AssertionError):
        validate_f1_structure_and_hygiene(mutated)


def test_t2_f1_02_rejects_online_only_non_physical_drift_in_doc01(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/01_plan_crecimiento_fb_ig.md"
    orig = doc.read_text(encoding="utf-8")
    mutated = _strip_words(
        orig,
        [
            r"estudio\s+f[ií]sico",
            r"presencial\w*",
            r"sal[oó]n\s+de\s+spinning",
            r"estudio\s+local",
            r"clase\s+muestra",
            r"clase\s+de\s+prueba",
            r"primera\s+rodada",
            r"bici\w*",
            r"reserv\w*",
            r"asistir",
        ],
    )
    mutated += "\nClases 100% online globales por streaming sin sede fisica.\n"
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f1_local_discoverability(mutated)
    with pytest.raises(AssertionError):
        validate_f1_physical_ctas_and_dm_funnel(mutated)

    hybrid = orig + "\nOferta principal: clases 100% online globales por Zoom sin asistir al salon.\n"
    with pytest.raises(AssertionError):
        validate_f1_local_discoverability(hybrid)


def test_t2_f1_03_rejects_missing_fb_groups_or_events_in_doc01(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/01_plan_crecimiento_fb_ig.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [r"grupos?", r"comunidad\s+local", r"eventos?", r"rodada\w*"],
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f1_pillars_and_cadence(mutated)


def test_t2_f1_04_rejects_english_stub_truncation_in_doc01(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/01_plan_crecimiento_fb_ig.md"
    stub = "\n".join(
        [
            "# Marketing Plan",
            "This is a short English stub that should be rejected by the E2E gate.",
            "We will post content every week for the fitness brand.",
        ]
        * 3
    )
    doc.write_text(stub, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f1_structure_and_hygiene(stub)


def test_t2_f1_05_real_doc01_has_no_secrets_or_template_tokens(
    workspace_root: Path,
) -> None:
    doc = workspace_root / "docs/01_plan_crecimiento_fb_ig.md"
    text = assert_clean_spanish_utf8(doc)
    assert not scan_secrets(doc), "Secrets found in docs/01"
    assert not find_unresolved_placeholders(text), "Placeholders found in docs/01"


# ===========================================================================
# F2 Boundaries (5 tests)
# ===========================================================================


def test_t2_f2_01_rejects_unresolved_todo_in_doc02(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    mutated = doc.read_text(encoding="utf-8") + "\nTODO: agregar precios de Neubox\n"
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f2_structure_and_target(mutated)


def test_t2_f2_02_rejects_missing_comparative_alternatives_in_doc02(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [
            r"solo\s+redes",
            r"[uú]nicamente\s+redes",
            r"redes\s+sociales\s+solas",
            r"landing(?:\s+page)?",
            r"sitio\s+est[aá]tico",
            r"html\s+est[aá]tico",
        ],
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f2_comparative_matrix(mutated)


def test_t2_f2_03_rejects_missing_verdict_in_doc02(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [
            r"veredicto",
            r"conclusi[oó]n",
            r"recomendaci[oó]n",
            r"s[ií]\s+condicional",
            r"s[ií]\s+conviene",
            r"viable",
            r"recomendado",
            r"aporta\s+valor",
        ],
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f2_verdict(mutated)


def test_t2_f2_04_rejects_missing_neubox_limits_in_doc02(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [r"inodos?", r"300[,.\s]?000", r"smtp", r"modsecurity", r"waf"],
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f2_neubox_limits(mutated)


def test_t2_f2_05_real_verdict_consistent_between_doc02_and_doc04(
    workspace_root: Path,
) -> None:
    doc02 = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    doc04 = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    validate_f2_verdict(doc02)
    assert "clubspinning.online" in normalize_es(doc04)
    assert "wordpress" in normalize_es(doc04)


# ===========================================================================
# F3 Boundaries (5 tests)
# ===========================================================================


def test_t2_f3_01_rejects_cadence_drift_away_from_2_3_days_in_doc02(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [
            r"cada\s+2\s*(?:-|–|a|o)\s*3\s+d[ií]as",
            r"2\s+a\s+3\s+d[ií]as",
            r"3\s+art[ií]culos\s+por\s+semana",
            r"lunes[^\n]{0,30}mi[eé]rcoles[^\n]{0,30}viernes",
        ],
    )
    mutated += "\nPublicar 1 articulo mensual solamente.\n"
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f3_cadence_2_to_3_days(mutated)


def test_t2_f3_02_rejects_omission_of_infographics_in_doc02(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [r"infograf[ií]a\w*", r"\bsvg\b", r"\bwebp\b"],
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f3_multiformat(mutated)


def test_t2_f3_03_rejects_one_way_only_missing_flywheel_in_doc02(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [r"flywheel", r"1[- ]a[- ]n", r"atomiz\w*", r"reutiliz\w*", r"social\s*(?:->|a|hacia)\s*blog"],
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f3_flywheel(mutated)


def test_t2_f3_04_guards_against_raw_self_hosted_mp4_uploads_in_doc02(
    workspace_root: Path, staged_workspace: Path
) -> None:
    real_doc02 = assert_clean_spanish_utf8(
        workspace_root / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    )
    validate_f3_multiformat(real_doc02)
    norm_real = normalize_es(real_doc02)
    assert not re.search(
        r"subir\s+(?:videos?\s+)?mp4\s+(?:pesados\s+)?directamente\s+a\s+wordpress",
        norm_real,
    )

    doc = staged_workspace / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [r"youtube", r"vimeo", r"embebid\w*", r"extern\w*"],
    )
    mutated += "\nSubir todos los videos MP4 pesados directamente a WordPress.\n"
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f3_multiformat(mutated)


def test_t2_f3_05_rejects_pure_info_blog_lacking_spinning_cta_in_doc02(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/02_evaluacion_estrategia_wordpress_neubox.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [
            r"clase\s+muestra",
            r"clase\s+de\s+prueba",
            r"primera\s+rodada",
            r"whatsapp",
            r"reserv\w*",
            r"practicar\s+spinning",
        ],
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f2_conversion_rationale(mutated)


# ===========================================================================
# F4 Boundaries (5 tests)
# ===========================================================================


def _check_doc04_tls_wp_rest(doc04_text: str) -> None:
    assert "http://clubspinning.online/wp-json" not in doc04_text.lower(), (
        "Insecure http:// WP REST API endpoint in docs/04"
    )
    validate_f4_neubox_cpanel_ssl_php(doc04_text)


_PS1_EXEC_RE = re.compile(
    r"(?:\b(?:powershell|pwsh)(?:\.exe)?\s+(?:[^\n]*[a-z0-9_-]\.ps1\b)|"
    r"(?:^|\s)-file\s+[^\s\"']*\.ps1\b|"
    r"(?:\.\\|\./)[a-z0-9_./\\-]*[a-z0-9_-]\.ps1\b)"
)
_PS1_VALID_WARNING_RE = re.compile(
    r"\b(?:no\s+(?:usar|ejecutar|utilizar|crear|requiere|necesita|depender)|"
    r"sin\s+(?:scripts?\s+|archivos?\s+)?`?\.ps1\b|"
    r"evita\w*|prohibi\w*|nunca|bloquea\w*|restring\w*|descart\w*|rechaz\w*|omit\w*|excluy\w*|"
    r"no\s+permit\w*|incompatib\w*|en\s+(?:vez|lugar)\s+de\s+(?:scripts?\s+)?`?\.ps1\b)"
)
_PS1_EXPLICIT_NEG_EXEC_RE = re.compile(
    r"\b(?:no|nunca|evita\w*|prohibi\w*)\s+(?:ejecut\w*|corr\w*|us\w*|lanz\w*)\b"
)


def _check_doc04_no_ps1_prescriptions(doc04_text: str) -> None:
    for line in doc04_text.splitlines():
        low = normalize_es(line)
        if ".ps1" not in low:
            continue
        if _PS1_EXEC_RE.search(low) and not _PS1_EXPLICIT_NEG_EXEC_RE.search(low):
            raise AssertionError(f"Disallowed .ps1 execution instruction: {line}")
        if not _PS1_VALID_WARNING_RE.search(low):
            raise AssertionError(
                f"Disallowed .ps1 instruction without prohibition: {line}"
            )


def test_t2_f4_01_rejects_insecure_http_wp_rest_in_doc04(
    workspace_root: Path, staged_workspace: Path
) -> None:
    real_text = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    _check_doc04_tls_wp_rest(real_text)

    doc = staged_workspace / "docs/04_guia_configuracion_despliegue.md"
    mutated = doc.read_text(encoding="utf-8") + "\nhttp://clubspinning.online/wp-json/wp/v2/posts\n"
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        _check_doc04_tls_wp_rest(mutated)


def test_t2_f4_02_rejects_missing_disable_wp_cron_in_doc04(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/04_guia_configuracion_despliegue.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"), [r"DISABLE_WP_CRON", r"wp-cron\.php", r"\bcron\b"]
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f4_wp_hardening(mutated)


def test_t2_f4_03_rejects_missing_htaccess_and_modsecurity_in_doc04(
    staged_workspace: Path,
) -> None:
    doc = staged_workspace / "docs/04_guia_configuracion_despliegue.md"
    mutated = _strip_words(
        doc.read_text(encoding="utf-8"),
        [r"HTTP_AUTHORIZATION", r"htaccess", r"ModSecurity"],
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f4_wp_hardening(mutated)


def test_t2_f4_04_detects_leaked_meta_token_in_doc04(
    workspace_root: Path, staged_workspace: Path
) -> None:
    real_doc = workspace_root / "docs/04_guia_configuracion_despliegue.md"
    assert not scan_secrets(real_doc), "Real docs/04 leaked a secret pattern"

    staged_doc = staged_workspace / "docs/04_guia_configuracion_despliegue.md"
    synthetic_meta = "EAAB" + "wzLixnjYBO1234567890ABCDEFGH"
    staged_doc.write_text(
        staged_doc.read_text(encoding="utf-8") + f"\nToken: {synthetic_meta}\n",
        encoding="utf-8",
    )
    findings = scan_secrets(staged_doc)
    assert findings, "scan_secrets failed to detect injected Meta token in docs/04"


def test_t2_f4_05_rejects_ps1_execution_prescriptions_in_doc04(
    workspace_root: Path, staged_workspace: Path
) -> None:
    real_text = assert_clean_spanish_utf8(
        workspace_root / "docs/04_guia_configuracion_despliegue.md"
    )
    _check_doc04_no_ps1_prescriptions(real_text)

    doc = staged_workspace / "docs/04_guia_configuracion_despliegue.md"
    orig_doc04 = doc.read_text(encoding="utf-8")
    mutated = (
        orig_doc04
        + "\nEjecuta: powershell -ExecutionPolicy Bypass -File scripts/run.ps1\n"
    )
    doc.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        _check_doc04_no_ps1_prescriptions(mutated)

    sneaky = (
        orig_doc04
        + "\nEjecuta sin problema: powershell -File scripts/run.ps1\n"
    )
    with pytest.raises(AssertionError):
        _check_doc04_no_ps1_prescriptions(sneaky)


# ===========================================================================
# F5 Boundaries (5 tests)
# ===========================================================================


def test_t2_f5_01_rejects_embedded_ghp_secret_in_config(
    staged_workspace: Path,
) -> None:
    synthetic_ghp = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
    mutate_json(
        staged_workspace / "config/studio.example.json",
        lambda d: {**d, "debug_token": synthetic_ghp},
    )
    res = run_cli(
        ["validate", "--config-dir", "config", "--strict-secrets"],
        cwd=staged_workspace,
    )
    assert res.returncode != 0, "validate --strict-secrets failed to reject ghp_ token"


def test_t2_f5_02_rejects_embedded_meta_eaab_and_sk_tokens_in_env_example(
    staged_workspace: Path,
) -> None:
    synthetic_meta = "EAAB" + "SyntheticToken1234567890abcd"
    synthetic_sk = "sk-" + "SyntheticKey1234567890abcdef"
    env_ex = staged_workspace / ".env.example"
    env_ex.write_text(
        env_ex.read_text(encoding="utf-8")
        + f"\nMETA_ACCESS_TOKEN={synthetic_meta}\nOPENAI_API_KEY={synthetic_sk}\n",
        encoding="utf-8",
    )
    res = run_cli(
        ["validate", "--config-dir", "config", "--strict-secrets"],
        cwd=staged_workspace,
    )
    assert res.returncode != 0, "validate --strict-secrets failed to reject tokens in .env.example"


def test_t2_f5_03_rejects_non_https_wp_base_url(staged_workspace: Path) -> None:
    def _break_wp_url(d: dict[str, Any]) -> dict[str, Any]:
        updated = json.loads(json.dumps(d))
        if isinstance(updated.get("wordpress"), dict):
            updated["wordpress"]["base_url"] = "http://clubspinning.online"
        else:
            updated["wp_base_url"] = "http://clubspinning.online"
        return updated

    mutate_json(staged_workspace / "config/channels.example.json", _break_wp_url)
    res = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    assert res.returncode != 0, "validate failed to reject http:// wp_base_url"


def test_t2_f5_04_rejects_malformed_json_in_cadence_config(
    staged_workspace: Path,
) -> None:
    (staged_workspace / "config/cadence.json").write_text(
        "{invalid json", encoding="utf-8"
    )
    r_val = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    assert r_val.returncode != 0
    r_run = run_cli(
        ["run-cycle", "--date", "2026-11-23", "--dry-run"], cwd=staged_workspace
    )
    assert r_run.returncode != 0


def test_t2_f5_05_rejects_missing_studio_config(staged_workspace: Path) -> None:
    (staged_workspace / "config/studio.example.json").unlink()
    r_val = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    assert r_val.returncode != 0
    r_run = run_cli(
        ["run-cycle", "--date", "2026-11-23", "--dry-run"], cwd=staged_workspace
    )
    assert r_run.returncode != 0


# ===========================================================================
# F6 Boundaries (5 tests)
# ===========================================================================


def test_t2_f6_01_rejects_unresolved_todo_tbd_in_template(
    staged_workspace: Path,
) -> None:
    tpl = staged_workspace / "templates/instagram/caption_local.md"
    tpl.write_text(
        tpl.read_text(encoding="utf-8") + "\nTODO: definir llamada a la accion\n",
        encoding="utf-8",
    )
    res = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    assert res.returncode != 0, "validate failed to reject TODO stub in template"


def test_t2_f6_02_rejects_unrendered_double_brace_in_template_render(
    tmp_path: Path, staged_workspace: Path
) -> None:
    tpl = staged_workspace / "templates/facebook/post_comunidad_local.md"
    tpl.write_text(
        tpl.read_text(encoding="utf-8") + "\n{{variable_no_definida_999}}\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "out_unrendered"
    state_file = tmp_path / "state.json"
    res = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--channel",
            "fb",
            "--dry-run",
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ],
        cwd=staged_workspace,
    )
    assert res.returncode != 0, "run-cycle failed to reject undefined {{...}} variable"


def test_t2_f6_03_rejects_invalid_or_empty_topic_backlog(
    staged_workspace: Path,
) -> None:
    backlog = staged_workspace / "data/topic_backlog.json"
    backlog.write_text("[]", encoding="utf-8")
    r_val = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    r_run = run_cli(
        ["run-cycle", "--date", "2026-11-23", "--dry-run"], cwd=staged_workspace
    )
    assert r_val.returncode != 0 or r_run.returncode != 0

    backlog.write_text("{corrupt", encoding="utf-8")
    r_val2 = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    assert r_val2.returncode != 0


def test_t2_f6_04_rejects_malformed_svg_template(staged_workspace: Path) -> None:
    svg = staged_workspace / "templates/wordpress/infografia_base.svg"
    svg.write_text("<svg viewBox='0 0 100 100'><rect", encoding="utf-8")
    res = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    assert res.returncode != 0, "validate failed to reject malformed SVG"


def test_t2_f6_05_rejects_missing_or_corrupt_metrics_file(
    tmp_path: Path, staged_workspace: Path
) -> None:
    out_dir = tmp_path / "out_bad_metrics"
    r_missing = run_cli(
        [
            "weekly-report",
            "--metrics",
            "nonexistent_metrics.json",
            "--date",
            "2026-11-30",
            "--out-dir",
            str(out_dir),
        ],
        cwd=staged_workspace,
    )
    assert r_missing.returncode != 0

    (staged_workspace / "data/sample_metrics.json").write_text(
        "{not valid json", encoding="utf-8"
    )
    r_corrupt = run_cli(
        [
            "weekly-report",
            "--metrics",
            "data/sample_metrics.json",
            "--date",
            "2026-11-30",
            "--out-dir",
            str(out_dir),
        ],
        cwd=staged_workspace,
    )
    assert r_corrupt.returncode != 0


# ===========================================================================
# F7 Boundaries (6 tests)
# ===========================================================================


def _find_backlog_list(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("topics", "items", "backlog", "queue", "posts", "entries"):
            val = data.get(key)
            if isinstance(val, list):
                return val
    return []


def test_t2_f7_01_rejects_ig_carousel_over_10_slides(
    tmp_path: Path, staged_workspace: Path
) -> None:
    def _mutate_carousel(data: Any) -> Any:
        items = _find_backlog_list(data)
        target = None
        for item in items:
            if not isinstance(item, dict):
                continue
            blob = json.dumps(item, ensure_ascii=False).lower()
            if "carousel" in blob or "carrusel" in blob or "slides" in item or "children" in item:
                target = item
                break
        if target is None and items:
            target = items[0]
        if isinstance(target, dict):
            over_slides = [f"Slide {i}" for i in range(1, 12)]
            mutated_any = False
            if isinstance(target.get("carousel"), dict):
                target["carousel"]["total_slides"] = 11
                target["carousel"]["slides"] = [
                    {
                        "numero": i,
                        "encabezado": f"Slide {i}",
                        "cuerpo": f"Detalle {i}",
                        "visual_nota": f"Nota {i}",
                    }
                    for i in range(1, 12)
                ]
                mutated_any = True
            for k in ("slides", "carousel_slides", "children", "media_urls", "items"):
                if isinstance(target.get(k), list):
                    target[k] = [f"https://clubspinning.online/img/s{i}.jpg" if "url" in k or k == "children" else f"Slide {i}" for i in range(1, 12)]
                    mutated_any = True
            for k in ("slides_count", "num_slides", "slide_count"):
                if isinstance(target.get(k), int):
                    target[k] = 11
                    mutated_any = True
            if not mutated_any:
                target["slides"] = over_slides
                target["children"] = [
                    f"https://clubspinning.online/img/s{i}.jpg" for i in range(1, 12)
                ]
        return data

    mutate_json(staged_workspace / "data/topic_backlog.json", _mutate_carousel)
    r_val = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    r_run = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "ig",
            "--dry-run",
            "--out-dir",
            str(tmp_path / "out_carousel"),
            "--state-file",
            str(tmp_path / "state.json"),
        ],
        cwd=staged_workspace,
    )
    assert r_val.returncode != 0 or r_run.returncode != 0, (
        "Failed to reject >10 IG carousel slides"
    )


def _insert_inside_caption(raw: str, addition: str) -> str:
    marker = "<!-- CAPTION_END -->"
    if marker in raw:
        return raw.replace(marker, addition + "\n" + marker, 1)
    return raw + "\n" + addition


def test_t2_f7_02_rejects_ig_caption_over_2200_chars(
    tmp_path: Path, staged_workspace: Path
) -> None:
    long_text = "Pedalea hoy en nuestro estudio presencial de spinning. " * 50
    for tpl_rel in (
        "templates/instagram/caption_local.md",
        "templates/instagram/carousel_slides.md",
        "templates/instagram/reel_script.md",
    ):
        tpl = staged_workspace / tpl_rel
        tpl.write_text(
            _insert_inside_caption(tpl.read_text(encoding="utf-8"), long_text),
            encoding="utf-8",
        )

    def _pad_ig_items(data: Any) -> Any:
        for item in _find_backlog_list(data):
            if not isinstance(item, dict):
                continue
            for key in (
                "caption",
                "ig_caption",
                "copy",
                "body",
                "hook",
                "summary",
                "resumen_ejecutivo",
                "cta_estudio_local",
            ):
                if isinstance(item.get(key), str):
                    item[key] = long_text
        return data

    mutate_json(staged_workspace / "data/topic_backlog.json", _pad_ig_items)
    r_val = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    r_run = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "ig",
            "--dry-run",
            "--out-dir",
            str(tmp_path / "out_caption"),
            "--state-file",
            str(tmp_path / "state.json"),
        ],
        cwd=staged_workspace,
    )
    assert r_val.returncode != 0 or r_run.returncode != 0, (
        "Failed to reject >2200 char IG caption"
    )


def test_t2_f7_03_rejects_ig_hashtags_over_30(
    tmp_path: Path, staged_workspace: Path
) -> None:
    tags = [f"#spin{i}" for i in range(1, 32)]
    mutate_json(
        staged_workspace / "config/studio.example.json",
        lambda d: {**d, "hashtags_locales": tags},
    )
    tpl = staged_workspace / "templates/instagram/caption_local.md"
    tpl.write_text(
        _insert_inside_caption(tpl.read_text(encoding="utf-8"), " ".join(tags)),
        encoding="utf-8",
    )
    r_val = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    r_run = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-25",
            "--channel",
            "ig",
            "--dry-run",
            "--out-dir",
            str(tmp_path / "out_tags"),
            "--state-file",
            str(tmp_path / "state.json"),
        ],
        cwd=staged_workspace,
    )
    assert r_val.returncode != 0 or r_run.returncode != 0, (
        "Failed to reject >30 IG hashtags"
    )


def test_t2_f7_04_rejects_fb_scheduled_publish_time_out_of_10m_30d_window(
    tmp_path: Path, workspace_root: Path
) -> None:
    # Part A: Invalid cadence bounds (wp_min_interval_days <= 0 or min > max, plus FB schedule delay)
    stage_bad = stage_workspace(tmp_path / "bad_cad", source_root=workspace_root)
    cadence_path = stage_bad / "config/cadence.json"
    cadence_orig = json.loads(cadence_path.read_text(encoding="utf-8"))

    def _break_cadence(d: dict[str, Any]) -> dict[str, Any]:
        updated = json.loads(json.dumps(d))
        if isinstance(updated.get("wordpress"), dict):
            updated["wordpress"]["wp_min_interval_days"] = 0
            updated["wordpress"]["wp_max_interval_days"] = 1
        else:
            updated["wp_min_interval_days"] = 0
            updated["wp_max_interval_days"] = 1
        fb_cfg = updated.get("facebook")
        if isinstance(fb_cfg, dict) and isinstance(fb_cfg.get("constraints"), dict):
            fb_cfg["constraints"]["schedule_min_minutes"] = 2
        for k, v in list(updated.items()):
            low = k.lower()
            if "fb" in low and any(
                t in low for t in ("delay", "offset", "minutes", "ahead", "schedule")
            ):
                if isinstance(v, (int, float)):
                    updated[k] = 2  # < 10 minutes
        return updated

    mutate_json(cadence_path, _break_cadence)
    r_val = run_cli(["validate", "--config-dir", "config"], cwd=stage_bad)
    r_run = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "fb",
            "--dry-run",
            "--out-dir",
            str(tmp_path / "out_bad_fb"),
            "--state-file",
            str(tmp_path / "state_bad_fb.json"),
        ],
        cwd=stage_bad,
    )
    assert r_val.returncode != 0 or r_run.returncode != 0, (
        f"Invalid cadence bounds accepted: {cadence_orig}"
    )

    # Part B: Verify configured FB scheduling bounds (10m..30d) and non-vacuous FB payloads
    stage_ok = stage_workspace(tmp_path / "ok_fb", source_root=workspace_root)
    cad_ok = json.loads((stage_ok / "config/cadence.json").read_text(encoding="utf-8"))
    ch_ok = json.loads((stage_ok / "config/channels.example.json").read_text(encoding="utf-8"))
    fb_constraints = (cad_ok.get("facebook") or {}).get("constraints") or {}
    fb_channels = ((ch_ok.get("meta") or {}).get("facebook")) or {}
    if fb_constraints:
        assert fb_constraints.get("schedule_min_minutes") == 10
        assert fb_constraints.get("schedule_max_days") == 30
    if fb_channels:
        assert fb_channels.get("schedule_min_minutes") == 10
        assert fb_channels.get("schedule_max_days") == 30

    out_ok = tmp_path / "out_ok_fb"
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    now_s = int(time.time())
    r_ok = run_cli(
        [
            "run-cycle",
            "--date",
            tomorrow,
            "--channel",
            "fb",
            "--dry-run",
            "--out-dir",
            str(out_ok),
            "--state-file",
            str(tmp_path / "state_ok_fb.json"),
        ],
        cwd=stage_ok,
    )
    assert r_ok.returncode == 0, r_ok.stderr
    payloads_ok = extract_http_payloads(out_ok)
    assert len(payloads_ok) >= 1, "No simulated HTTP payloads emitted for FB run-cycle"
    fb_payloads = [rec for rec in payloads_ok if payload_channel(rec) == "fb"]
    assert len(fb_payloads) >= 1, f"Expected >=1 FB payload in {out_ok}, got {payloads_ok}"

    for rec in fb_payloads:
        body = payload_body_dict(rec)
        assert "published" in body and isinstance(body["published"], bool), (
            f"FB payload missing boolean 'published': {body}"
        )
        if "scheduled_publish_time" in body or body["published"] is False:
            assert "scheduled_publish_time" in body, (
                "FB post with published=False must include scheduled_publish_time"
            )
            ts = body["scheduled_publish_time"]
            assert isinstance(ts, int) and not isinstance(ts, bool)
            assert 1_000_000_000 <= ts < 10_000_000_000, (
                f"scheduled_publish_time must be 10-digit UNIX seconds, got {ts}"
            )
            assert body.get("published") is False, (
                "FB scheduled post must have published=False"
            )
            delta = ts - now_s
            assert 600 <= delta <= 2_592_000 + 86_400, (
                f"FB scheduled_publish_time delta out of 10m..30d window: {delta}s"
            )
        else:
            assert body["published"] is True
            assert str(body.get("message", "")).strip(), (
                "FB feed payload missing message"
            )


def test_t2_f7_05_rejects_invalid_date_and_unknown_channel(
    tmp_path: Path, staged_workspace: Path
) -> None:
    r_date = run_cli(
        [
            "run-cycle",
            "--date",
            "24/11/2026",
            "--out-dir",
            str(tmp_path / "o1"),
            "--state-file",
            str(tmp_path / "s1.json"),
        ],
        cwd=staged_workspace,
    )
    assert r_date.returncode != 0

    r_chan = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "tiktok",
            "--out-dir",
            str(tmp_path / "o2"),
            "--state-file",
            str(tmp_path / "s2.json"),
        ],
        cwd=staged_workspace,
    )
    assert r_chan.returncode != 0


def test_t2_f7_06_duplicate_same_day_run_cycle_emits_no_duplicate_posts(
    tmp_path: Path, staged_workspace: Path
) -> None:
    out_dir = tmp_path / "dup_out"
    state_file = tmp_path / "dup_state.json"
    cmd = [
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
    r1 = run_cli(cmd, cwd=staged_workspace)
    assert r1.returncode == 0, r1.stderr
    files_1 = {
        p for k, lst in collect_outbox_artifacts(out_dir).items() if k != "jsonl" for p in lst
    }
    payloads_1 = len(extract_http_payloads(out_dir))
    assert len(files_1) >= 3, f"Expected >=3 files on first run, got {len(files_1)}"
    assert payloads_1 >= 2, f"Expected >=2 HTTP payloads on first run, got {payloads_1}"

    r2 = run_cli(cmd, cwd=staged_workspace)
    assert r2.returncode == 0, r2.stderr
    files_2 = {
        p for k, lst in collect_outbox_artifacts(out_dir).items() if k != "jsonl" for p in lst
    }
    payloads_2 = len(extract_http_payloads(out_dir))
    assert files_2 == files_1
    assert payloads_2 == payloads_1


# ===========================================================================
# F8 Boundaries (6 tests)
# ===========================================================================


def _dummy_live_env() -> dict[str, str]:
    return {
        "WP_USERNAME": "bot_user",
        "WP_APP_PASSWORD": "dummy_app_password_val",
        "META_PAGE_ID": "123456789012",
        "META_IG_USER_ID": "987654321098",
        "META_ACCESS_TOKEN": "EAAB" + "DummyLiveToken1234567890",
    }


def test_t2_f8_01_live_refuses_when_allow_live_publish_false_or_unset(
    tmp_path: Path, staged_workspace: Path
) -> None:
    env_false = {**_dummy_live_env(), "ALLOW_LIVE_PUBLISH": "false"}
    r1 = run_cli(
        [
            "run-cycle",
            "--live",
            "--date",
            "2026-11-23",
            "--out-dir",
            str(tmp_path / "o1"),
            "--state-file",
            str(tmp_path / "s1.json"),
        ],
        cwd=staged_workspace,
        env_overrides=env_false,
    )
    assert r1.returncode != 0

    r2 = run_cli(
        [
            "run-cycle",
            "--live",
            "--date",
            "2026-11-23",
            "--out-dir",
            str(tmp_path / "o2"),
            "--state-file",
            str(tmp_path / "s2.json"),
        ],
        cwd=staged_workspace,
        env_overrides=_dummy_live_env(),
    )
    assert r2.returncode != 0


def test_t2_f8_02_live_refuses_when_required_env_vars_missing(
    tmp_path: Path, staged_workspace: Path
) -> None:
    res = run_cli(
        [
            "run-cycle",
            "--live",
            "--date",
            "2026-11-23",
            "--out-dir",
            str(tmp_path / "o_missing"),
            "--state-file",
            str(tmp_path / "s_missing.json"),
        ],
        cwd=staged_workspace,
        env_overrides={"ALLOW_LIVE_PUBLISH": "true", "WP_USERNAME": "bot_user"},
    )
    assert res.returncode != 0


def test_t2_f8_03_live_refuses_when_wp_url_not_https(
    tmp_path: Path, staged_workspace: Path
) -> None:
    def _break_wp_url(d: dict[str, Any]) -> dict[str, Any]:
        updated = json.loads(json.dumps(d))
        if isinstance(updated.get("wordpress"), dict):
            updated["wordpress"]["base_url"] = "http://clubspinning.online"
        else:
            updated["wp_base_url"] = "http://clubspinning.online"
        return updated

    mutate_json(staged_workspace / "config/channels.example.json", _break_wp_url)
    env_all = {**_dummy_live_env(), "ALLOW_LIVE_PUBLISH": "true"}
    res = run_cli(
        [
            "run-cycle",
            "--live",
            "--channel",
            "wp",
            "--date",
            "2026-11-23",
            "--out-dir",
            str(tmp_path / "o_http"),
            "--state-file",
            str(tmp_path / "s_http.json"),
        ],
        cwd=staged_workspace,
        env_overrides=env_all,
    )
    assert res.returncode != 0
    assert "https" in (res.stderr + res.stdout).lower(), (
        f"Expected HTTPS refusal message, got stdout={res.stdout!r}, stderr={res.stderr!r}"
    )


def test_t2_f8_04_simulate_rejects_zero_and_negative_days(
    tmp_path: Path, staged_workspace: Path
) -> None:
    for bad_days in ("0", "-5"):
        res = run_cli(
            [
                "simulate",
                "--start-date",
                "2026-11-23",
                "--days",
                bad_days,
                "--out-dir",
                str(tmp_path / f"sim_{bad_days}"),
            ],
            cwd=staged_workspace,
        )
        assert res.returncode != 0, f"simulate accepted --days {bad_days}"


def test_t2_f8_05_audit_log_redacts_runtime_secrets(
    tmp_path: Path, staged_workspace: Path
) -> None:
    canary_pw = "CanaryWpSecretValue987"
    canary_meta = "EAAB" + "CanaryMetaSecretToken987654"
    out_dir = tmp_path / "out_canary"
    state_file = tmp_path / "state_canary.json"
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
        cwd=staged_workspace,
        env_overrides={
            "WP_USERNAME": "studio_bot",
            "WP_APP_PASSWORD": canary_pw,
            "META_ACCESS_TOKEN": canary_meta,
        },
    )
    assert res.returncode == 0, res.stderr
    assert canary_pw not in res.stdout and canary_pw not in res.stderr
    assert canary_meta not in res.stdout and canary_meta not in res.stderr
    audit_entries = load_audit_entries(out_dir)
    assert len(audit_entries) >= 1, f"No audit.jsonl entries written in {out_dir}"
    out_files = [p for p in sorted(out_dir.rglob("*")) if p.is_file()]
    assert len(out_files) >= 1, f"No output files written in {out_dir}"
    for p in out_files:
        content = p.read_text(encoding="utf-8", errors="replace")
        assert canary_pw not in content, f"WP password leaked in {p}"
        assert canary_meta not in content, f"Meta token leaked in {p}"


def test_t2_f8_06_weekly_report_rejects_invalid_date(
    tmp_path: Path, staged_workspace: Path
) -> None:
    res = run_cli(
        [
            "weekly-report",
            "--metrics",
            "data/sample_metrics.json",
            "--date",
            "2026-99-99",
            "--out-dir",
            str(tmp_path / "out_bad_date"),
        ],
        cwd=staged_workspace,
    )
    assert res.returncode != 0


# ===========================================================================
# F9 Boundaries (5 tests)
# ===========================================================================


def test_t2_f9_01_detects_ghost_repo_file_in_doc03(
    staged_workspace: Path,
) -> None:
    doc03 = staged_workspace / "docs/03_estrategia_automatizaciones_agente.md"
    mutated = (
        doc03.read_text(encoding="utf-8")
        + "\n- Modulo futuro: `automation/ghost_publisher.py`\n"
    )
    doc03.write_text(mutated, encoding="utf-8")
    refs = extract_static_repo_refs(mutated)
    assert "automation/ghost_publisher.py" in refs
    missing = [
        r
        for r in refs
        if not repo_ref_exists(r, workspace_root=staged_workspace, doc_path=doc03)
    ]
    assert "automation/ghost_publisher.py" in missing


def test_t2_f9_02_detects_ghost_cli_subcommand_in_readme(
    staged_workspace: Path,
) -> None:
    readme = staged_workspace / "README.md"
    mutated = (
        readme.read_text(encoding="utf-8")
        + "\n```powershell\npython -m automation.cli deploy-magic --fast\n```\n"
    )
    readme.write_text(mutated, encoding="utf-8")
    res = run_cli(["--help"], cwd=staged_workspace)
    assert res.returncode == 0
    help_text = res.stdout + "\n" + res.stderr
    valid_cmds = parse_cli_help_subcommands(help_text)
    documented_cmds = extract_documented_cli_subcommands(mutated)
    assert "deploy-magic" in documented_cmds
    ghost_cmds = sorted(documented_cmds - valid_cmds)
    assert "deploy-magic" in ghost_cmds


def test_t2_f9_03_rejects_missing_rubric3_attributes_in_doc03(
    staged_workspace: Path,
) -> None:
    doc03 = staged_workspace / "docs/03_estrategia_automatizaciones_agente.md"
    mutated = _strip_words(
        doc03.read_text(encoding="utf-8"),
        [
            r"puntos?\s+de\s+control",
            r"checkpoints?",
            r"validaci[oó]n\s+humana",
            r"supervisi[oó]n",
        ],
    )
    doc03.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        validate_f9_rubric3_columns(mutated)


def test_t2_f9_04_rejects_broken_markdown_links_in_readme_and_docs(
    workspace_root: Path, staged_workspace: Path
) -> None:
    total_links = 0
    for rel in (
        "README.md",
        "docs/01_plan_crecimiento_fb_ig.md",
        "docs/02_evaluacion_estrategia_wordpress_neubox.md",
        "docs/03_estrategia_automatizaciones_agente.md",
        "docs/04_guia_configuracion_despliegue.md",
    ):
        doc_path = workspace_root / rel
        txt = assert_clean_spanish_utf8(doc_path)
        for lnk in extract_markdown_links(txt):
            assert repo_ref_exists(
                lnk, workspace_root=workspace_root, doc_path=doc_path
            ), f"Broken link in {rel}: {lnk}"
            total_links += 1
    assert total_links >= 1, "Expected >=1 relative Markdown link across core docs"

    staged_readme = staged_workspace / "README.md"
    mutated = staged_readme.read_text(encoding="utf-8") + "\n[Guia](docs/99_inexistente.md)\n"
    staged_readme.write_text(mutated, encoding="utf-8")
    broken = [
        lnk
        for lnk in extract_markdown_links(mutated)
        if not repo_ref_exists(
            lnk, workspace_root=staged_workspace, doc_path=staged_readme
        )
    ]
    assert "docs/99_inexistente.md" in broken


def test_t2_f9_05_detects_cadence_mismatch_between_doc03_and_cadence_json(
    staged_workspace: Path,
) -> None:
    def _drift_cadence(d: dict[str, Any]) -> dict[str, Any]:
        updated = json.loads(json.dumps(d))
        if isinstance(updated.get("wordpress"), dict):
            updated["wordpress"]["wp_min_interval_days"] = 7
            updated["wordpress"]["wp_max_interval_days"] = 14
        else:
            updated["wp_min_interval_days"] = 7
            updated["wp_max_interval_days"] = 14
        return updated

    mutate_json(staged_workspace / "config/cadence.json", _drift_cadence)
    doc03_text = (
        staged_workspace / "docs/03_estrategia_automatizaciones_agente.md"
    ).read_text(encoding="utf-8")
    cadence_data = json.loads(
        (staged_workspace / "config/cadence.json").read_text(encoding="utf-8")
    )
    with pytest.raises(AssertionError):
        validate_f9_cadence_sync(doc03_text, cadence_data)


# ===========================================================================
# F10 Boundaries (5 tests)
# ===========================================================================


def test_t2_f10_01_secret_scanner_detects_tokens_ignores_placeholders(
    workspace_root: Path,
) -> None:
    tok_ghp = "ghp_" + "SyntheticToken1234567890abcdef"
    tok_meta = "EAAB" + "SyntheticMetaToken1234567890"
    tok_sk = "sk-" + "SyntheticOpenAiKey1234567890"
    tok_url = "https://" + "user:RealPass99@" + "clubspinning.online/wp"
    tok_html_bypass = "<p>Ejemplo Token: " + "EAAB" + "RealSecretLeakedToken123456</p>"
    tok_comment_bypass = "# ejemplo: " + "ghp_" + "RealSecretToken1234567890abcd"
    tok_json_lower = '{"wp_app_password": "' + "RealHardcoded" + 'Password99"}'
    tok_wp_spaces_json = '{"wp_app_password"' + ': "abcd efgh ijkl mnop qrst"}'
    tok_wp_spaces_env = "WP_APP_PASSWORD" + '="abcd efgh ijkl mnop qrst"'
    tok_wp_spaces_phrase = '{"wp_app_password"' + ': "my secret pass 123"}'

    for sample in (
        tok_ghp,
        tok_meta,
        tok_sk,
        tok_url,
        tok_html_bypass,
        tok_comment_bypass,
        tok_json_lower,
        tok_wp_spaces_json,
        tok_wp_spaces_env,
        tok_wp_spaces_phrase,
    ):
        assert scan_secrets(sample), f"scan_secrets missed synthetic secret: {sample}"

    safe_samples = [
        "WP_APP_PASSWORD=CHANGE_ME_WP_APP_PASSWORD",
        'WP_APP_PASSWORD="CHANGE_ME_WP_APP_PASSWORD"',
        "META_ACCESS_TOKEN=CHANGE_ME_META_TOKEN",
        '{"wp_password_env": "WP_APP_PASSWORD"}',
        '{"wp_app_password": ""}',
        "https://usuario:CHANGE_ME@clubspinning.online",
    ]
    for safe in safe_samples:
        assert not scan_secrets(safe), f"False positive on safe placeholder: {safe}"

    validators_py = workspace_root / "automation/validators.py"
    if validators_py.is_file():
        assert not scan_secrets(validators_py), (
            f"False positive on {validators_py}"
        )


def test_t2_f10_02_placeholder_scanner_detects_stubs_and_braces() -> None:
    bad_inputs = [
        "Definir horario TBD antes de lanzar.",
        "TODO: completar direccion",
        "Seccion [COMPLETAR] con precio",
        "Hola {{ciudad_no_resuelta}}",
    ]
    for bad in bad_inputs:
        assert scan_placeholders(bad), f"Placeholder missed in: {bad}"

    clean_spanish = (
        "Todo el estudio presencial ofrece clases de spinning con atencion personalizada."
    )
    assert not scan_placeholders(clean_spanish), (
        "False positive on Spanish word 'Todo'!"
    )


def test_t2_f10_03_stage_workspace_isolates_mutations_from_repo(
    tmp_path: Path, workspace_root: Path
) -> None:
    origin = tmp_path / "mock_origin"
    (origin / "config").mkdir(parents=True)
    orig_bytes = b'{"nombre": "Club Spinning Original"}\n'
    (origin / "config/studio.example.json").write_bytes(orig_bytes)

    staged = stage_workspace(tmp_path / "stage_parent", source_root=origin)
    staged_cfg = staged / "config/studio.example.json"
    staged_cfg.write_text('{"nombre": "Mutated"}\n', encoding="utf-8")
    assert (origin / "config/studio.example.json").read_bytes() == orig_bytes

    real_cfg = workspace_root / "config/studio.example.json"
    if real_cfg.is_file():
        real_before = real_cfg.read_bytes()
        real_stage = stage_workspace(tmp_path / "real_stage", source_root=workspace_root)
        (real_stage / "config/studio.example.json").write_text("{}", encoding="utf-8")
        assert real_cfg.read_bytes() == real_before


def test_t2_f10_04_clean_env_strips_host_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("META_ACCESS_TOKEN", "EAAB" + "HostLeak1234567890")
    monkeypatch.setenv("WP_APP_PASSWORD", "host_secret_pw")
    monkeypatch.setenv("ALLOW_LIVE_PUBLISH", "true")

    cleaned = build_clean_env(tmp_path)
    assert "META_ACCESS_TOKEN" not in cleaned
    assert "WP_APP_PASSWORD" not in cleaned
    assert "ALLOW_LIVE_PUBLISH" not in cleaned
    assert cleaned["PYTHONUTF8"] == "1"

    nested_ig = {
        "channel": "ig",
        "url": "https://graph.facebook.com/v25.0/178414000001/media",
        "payload": {
            "body": {
                "media_type": "REELS",
                "alt_text": "bad_alt",
                "caption": "Z" * 3000,
            }
        },
    }
    unwrapped = payload_body_dict(nested_ig)
    assert unwrapped.get("media_type") == "REELS"
    assert unwrapped.get("alt_text") == "bad_alt"
    assert len(str(unwrapped.get("caption", ""))) == 3000


def test_t2_f10_05_cli_handles_spaced_accented_output_paths(
    tmp_path: Path, workspace_root: Path
) -> None:
    stage = stage_workspace(
        tmp_path,
        folder_name="Mkt Organico Cañón Norte",
        source_root=workspace_root,
    )
    out_dir = stage / "salida estudio ñáé" / "ciclo 1"
    state_file = stage / "estado ñáé" / "estado ciclo.json"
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
    assert out_dir.is_dir()
    artifacts = collect_outbox_artifacts(out_dir)
    assert any(artifacts.values()), "No files created inside accented/spaced path"
