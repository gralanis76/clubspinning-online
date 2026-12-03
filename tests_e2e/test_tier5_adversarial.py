"""Tier 5 — Opaque-Box Adversarial Hardening Tests (no automation.* imports)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from tests_e2e.conftest import (
    _looks_like_http_record,
    assert_clean_spanish_utf8,
    extract_http_payloads,
    mutate_json,
    payload_body_dict,
    run_cli,
    scan_secrets,
    stage_workspace,
)


def test_t5_e2e_workspace_root_clean_and_docs_aligned(workspace_root: Path) -> None:
    for stray in ("v", "outbox", "state", ".env"):
        assert not (workspace_root / stray).exists(), f"Stray path present in workspace root: {stray}"

    doc03 = assert_clean_spanish_utf8(
        workspace_root / "docs/03_estrategia_automatizaciones_agente.md"
    )
    assert "23 variables `kpi_fields`" not in doc03
    assert "21" in doc03 and "kpi_fields" in doc03 and "base_ctx" in doc03

    readme = assert_clean_spanish_utf8(workspace_root / "README.md")
    assert "test_tier5_adversarial.py" in readme


def test_t5_e2e_live_preflight_blocks_all_channels_when_meta_placeholder(
    tmp_path: Path, staged_workspace: Path
) -> None:
    out_dir = tmp_path / "out_preflight"
    state_file = tmp_path / "state_preflight.json"
    res = run_cli(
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
        ],
        cwd=staged_workspace,
        env_overrides={
            "ALLOW_LIVE_PUBLISH": "true",
            "WP_BASE_URL": "https://clubspinning.online",
            "WP_USERNAME": "bot_user",
            "WP_APP_PASSWORD": "dummy_wp_password_123",
            "META_IG_USER_ID": "CHANGE_ME_ig_id",
            "META_PAGE_ID": "CHANGE_ME_page_id",
            "META_ACCESS_TOKEN": "CHANGE_ME_meta_token",
        },
    )
    assert res.returncode != 0
    assert "Traceback" not in res.stderr
    assert not state_file.exists(), "State must not be created when pre-flight guard fails"
    assert not out_dir.exists() or not any(out_dir.rglob("*")), "No partial artifacts should be written"


def test_t5_e2e_live_rejects_wp_base_url_with_userinfo_without_leaking_secret(
    tmp_path: Path, staged_workspace: Path
) -> None:
    secret_pw = "SuperSecretBasicPw999"
    res = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--channel",
            "wp",
            "--live",
            "--out-dir",
            str(tmp_path / "out_userinfo"),
            "--state-file",
            str(tmp_path / "state_userinfo.json"),
        ],
        cwd=staged_workspace,
        env_overrides={
            "ALLOW_LIVE_PUBLISH": "true",
            "WP_BASE_URL": "https://" + "botuser" + f":{secret_pw}@" + "clubspinning.online",
            "WP_USERNAME": "bot_user",
            "WP_APP_PASSWORD": "dummy_wp_password_123",
        },
    )
    assert res.returncode != 0
    assert secret_pw not in res.stdout + res.stderr
    assert "Traceback" not in res.stderr


@pytest.mark.parametrize(
    "bad_env",
    [
        "WP_APP_PASSWORD" + '="unclosed\n',
        "WP_APP_PASSWORD" + '="abc\\"\n',
        "wp_app_password" + "=RealLowercaseSecret123\n",
        "WP_APP_PASSWORD" + '="abcd efgh ijkl mnop"\n',
        "WP_APP_PASSWORD" + '="CHANGE_ME_123 real_secret"\n',
    ],
)
def test_t5_e2e_validate_strict_secrets_rejects_malformed_and_bypass_dotenv(
    staged_workspace: Path, bad_env: str
) -> None:
    (staged_workspace / ".env").write_text(bad_env, encoding="utf-8")
    res = run_cli(
        ["validate", "--config-dir", "config", "--strict-secrets"],
        cwd=staged_workspace,
    )
    assert res.returncode != 0, f"validate accepted malformed/secret .env: {bad_env!r}"
    assert "Traceback" not in res.stderr


def test_t5_e2e_validate_rejects_aws_github_and_literal_config_app_password(
    staged_workspace: Path,
) -> None:
    (staged_workspace / "docs" / "leak_note.md").write_text(
        "AWS=" + "AKIA" + "IOSFODNN7EXAMPLE\nGH=" + "github_pat_" + "11AAAAAA01234567890123456789012345\n",
        encoding="utf-8",
    )
    r1 = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r1.returncode != 0
    (staged_workspace / "docs" / "leak_note.md").unlink()

    mutate_json(
        staged_workspace / "config/channels.example.json",
        lambda d: {**d, "wordpress": {**d["wordpress"], "app_password": "SYNTHETIC_RealPlaintextPassword123"}},
    )
    r2 = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r2.returncode != 0
    assert "Traceback" not in r2.stderr


def test_t5_e2e_missing_topic_slug_and_malformed_metrics_exit_without_traceback(
    tmp_path: Path, staged_workspace: Path
) -> None:
    def _drop_slug(data: dict) -> dict:
        del data["topics"][0]["slug"]
        return data

    mutate_json(staged_workspace / "data/topic_backlog.json", _drop_slug)
    r_slug = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-23",
            "--out-dir",
            str(tmp_path / "out_slug"),
            "--state-file",
            str(tmp_path / "state_slug.json"),
        ],
        cwd=staged_workspace,
    )
    assert r_slug.returncode != 0
    assert "Error:" in r_slug.stderr
    assert "Traceback" not in r_slug.stderr

    metrics_path = staged_workspace / "data/sample_metrics.json"
    raw_m = json.loads(metrics_path.read_text(encoding="utf-8"))
    raw_m["facebook"] = "invalid_section"
    metrics_path.write_text(json.dumps(raw_m), encoding="utf-8")
    r_met = run_cli(
        [
            "weekly-report",
            "--metrics",
            "data/sample_metrics.json",
            "--date",
            "2026-11-29",
            "--out-dir",
            str(tmp_path / "out_met"),
        ],
        cwd=staged_workspace,
    )
    assert r_met.returncode != 0
    assert "Error:" in r_met.stderr
    assert "Traceback" not in r_met.stderr


@pytest.mark.parametrize("slide_count", [5, 8])
def test_t5_e2e_carousel_supports_variable_2_to_10_slides_and_whatsapp_query(
    tmp_path: Path, staged_workspace: Path, slide_count: int
) -> None:
    mutate_json(
        staged_workspace / "config/studio.example.json",
        lambda d: {**d, "whatsapp_url_base": "https://api.whatsapp.com/send?phone=525500000000"},
    )

    def _set_slides(data: dict) -> dict:
        for t in data["topics"]:
            t["carousel"]["total_slides"] = slide_count
            t["carousel"]["slides"] = [
                {
                    "numero": i,
                    "encabezado": f"Paso {i}",
                    "cuerpo": f"Consejo presencial {i} en Del Valle.",
                    "visual_nota": f"Foto {i}",
                }
                for i in range(1, slide_count + 1)
            ]
        return data

    mutate_json(staged_workspace / "data/topic_backlog.json", _set_slides)
    r_val = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_val.returncode == 0, r_val.stderr + r_val.stdout

    out_dir = tmp_path / f"out_{slide_count}"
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
            str(tmp_path / f"state_{slide_count}.json"),
        ],
        cwd=staged_workspace,
    )
    assert r_run.returncode == 0, r_run.stderr

    # Verificar que los archivos MD no tengan doble '?' en enlaces WhatsApp
    md_texts = "\n".join(p.read_text(encoding="utf-8") for p in (out_dir / "2026-11-23").glob("*.md"))
    assert "phone=525500000000&text=" in md_texts
    assert "phone=525500000000?text=" not in md_texts

    # Verificar cantidad exacta de hijos en payload CAROUSEL
    payloads = extract_http_payloads(out_dir)
    carousel_parents = [
        payload_body_dict(p)
        for p in payloads
        if payload_body_dict(p).get("media_type") == "CAROUSEL"
    ]
    assert len(carousel_parents) == 1
    assert len(carousel_parents[0]["children"]) == slide_count


def test_t5_e2e_conftest_http_record_scanner_and_deep_unwrap_hardening(tmp_path: Path) -> None:
    # 1. audit.jsonl summary line con endpoint pero sin method/body no debe ser clasificada como HTTP record
    summary_only = {
        "timestamp": "2026-11-24T12:00:00Z",
        "mode": "dry_run",
        "channel": "fb",
        "endpoint": "https://graph.facebook.com/v25.0/123456/feed",
        "remote_id": "dryrun-fb-123",
    }
    assert not _looks_like_http_record(summary_only)
    audit_dir = tmp_path / "audit_only"
    audit_dir.mkdir()
    (audit_dir / "audit.jsonl").write_text(json.dumps(summary_only) + "\n", encoding="utf-8")
    assert extract_http_payloads(audit_dir) == []

    # 2. scan_secrets detecta comillas escapadas, passwords cortos, SMTP_PASSWORD y Basic auth
    assert scan_secrets("WP_APP_PASSWORD" + '="ab\\"RealLongSecret9999"')
    assert scan_secrets("WP_APP_PASSWORD" + '="p@ss123"')
    assert scan_secrets("SMTP_PASSWORD" + '="MyRealSmtpPassword99"')
    assert scan_secrets("Authorization: " + "Basic " + "YWJjcw==")
    assert not scan_secrets("Authorization: Basic ***REDACTED***")

    # 3. payload_body_dict desenvuelve 6 niveles
    deep_payload = {
        "data": {
            "payload": {
                "request_body": {
                    "body": {
                        "json": {
                            "params": {
                                "media_type": "REELS",
                                "alt_text": "FORBIDDEN_ALT",
                            }
                        }
                    }
                }
            }
        }
    }
    unwrapped = payload_body_dict(deep_payload)
    assert unwrapped.get("media_type") == "REELS"
    assert unwrapped.get("alt_text") == "FORBIDDEN_ALT"


def test_t5_e2e_r2_secret_bypasses_unquoted_space_json_escaped_quote_and_at_url(
    staged_workspace: Path,
) -> None:
    # 1. Unquoted .env con espacio después de CHANGE_ME_
    (staged_workspace / ".env").write_text(
        "WP_APP_PASSWORD" + "=CHANGE_ME_123 real_secret_after_space\n", encoding="utf-8"
    )
    r1 = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r1.returncode != 0
    assert "Traceback" not in r1.stderr
    (staged_workspace / ".env").unlink()

    # 2. JSON fuera de config/ con comilla escapada tras CHANGE_ME
    (staged_workspace / "data" / "extra_leak.json").write_text(
        '{"wp_app_password"' + ': "CHANGE_ME\\"real_secret"}\n', encoding="utf-8"
    )
    r2 = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r2.returncode != 0
    assert "Traceback" not in r2.stderr

    # 3. Paridad del escáner conftest.scan_secrets
    assert scan_secrets("WP_APP_PASSWORD" + "=CHANGE_ME_123 real_secret_after_space")
    assert not scan_secrets("WP_APP_PASSWORD" + "=CHANGE_ME_123 # comentario")
    assert scan_secrets('{"wp_app_password"' + ': "CHANGE_ME\\"real_secret"}')
    assert scan_secrets("https://" + "user:CHANGE_ME@real@" + "clubspinning.online/wp-json")


def test_t5_e2e_r2_malformed_pyproject_metrics_and_state_exit_cleanly(
    tmp_path: Path, staged_workspace: Path
) -> None:
    # G3: project = "not-a-table"
    (staged_workspace / "pyproject.toml").write_text('project = "not-a-table"\n', encoding="utf-8")
    r_toml = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    assert r_toml.returncode != 0
    assert "Traceback" not in r_toml.stderr

    # Restaurar pyproject.toml y mutar metrics para G4
    (staged_workspace / "pyproject.toml").write_text(
        '[project]\nname = "club-spinning"\nversion = "0.1.0"\ndependencies = []\n',
        encoding="utf-8",
    )
    mutate_json(
        staged_workspace / "data/sample_metrics.json",
        lambda d: {**d, "wordpress": {**d["wordpress"], "articulos_publicados": "bad_str"}},
    )
    r_met = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    assert r_met.returncode != 0
    assert "Traceback" not in r_met.stderr

    # G6: last_wp_post_date no-string en state JSON
    bad_state = tmp_path / "bad_state.json"
    bad_state.write_text('{"last_wp_post_date": 12345}', encoding="utf-8")
    r_st = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--out-dir",
            str(tmp_path / "out_bad_state"),
            "--state-file",
            str(bad_state),
        ],
        cwd=staged_workspace,
    )
    assert r_st.returncode != 0
    assert "Error:" in r_st.stderr
    assert "Traceback" not in r_st.stderr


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
def test_t5_e2e_r3_dotenv_unquoted_delimiter_bypasses_caught(
    staged_workspace: Path, suffix: str
) -> None:
    env_line = "WP_APP_PASSWORD" + "=CHANGE_ME_123" + suffix
    assert scan_secrets(env_line), f"scan_secrets missed string bypass: {env_line!r}"

    dotenv_path = staged_workspace / ".env"
    dotenv_path.write_text(env_line + "\n", encoding="utf-8")
    assert scan_secrets(dotenv_path), f"scan_secrets missed .env file bypass: {env_line!r}"

    res = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert res.returncode != 0, f"cli validate accepted .env bypass: {env_line!r}"
    assert "Traceback" not in res.stderr


def test_t5_e2e_r3_safe_comment_json_env_ptr_and_invalid_utf8_handled_cleanly(
    staged_workspace: Path,
) -> None:
    # Comentario inline con espacio previo en .env sigue permitido
    safe_line = "WP_APP_PASSWORD" + "=CHANGE_ME_123 # comentario seguro"
    assert not scan_secrets(safe_line)
    (staged_workspace / ".env").write_text(safe_line + "\n", encoding="utf-8")
    r_ok = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_ok.returncode == 0, r_ok.stderr + r_ok.stdout
    (staged_workspace / ".env").unlink()

    # Claves *_env / env_var con secretos literales fuera de config/ son rechazadas
    extra_json = staged_workspace / "data" / "extra_env_ptr.json"
    for body in (
        '{"wp_password_env"' + ': "super_secret_12345"}\n',
        '{"env_var"' + ': "super_secret_12345"}\n',
        '{"api_key_env"' + ': "super_secret_12345"}\n',
    ):
        assert scan_secrets(body), f"scan_secrets missed *_env/env_var JSON string: {body!r}"
        extra_json.write_text(body, encoding="utf-8")
        assert scan_secrets(extra_json), f"scan_secrets missed *_env/env_var JSON file: {body!r}"
        r_ptr = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
        assert r_ptr.returncode != 0
        assert "Traceback" not in r_ptr.stderr

    # Punteros válidos a nombres de variables de entorno en JSON son permitidos
    valid_json_ptr = '{"wp_password_env"' + ': "WP_APP_PASSWORD"}\n'
    assert not scan_secrets(valid_json_ptr)
    extra_json.write_text(valid_json_ptr, encoding="utf-8")
    assert not scan_secrets(extra_json)
    r_ptr_ok = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_ptr_ok.returncode == 0, r_ptr_ok.stderr + r_ptr_ok.stdout
    extra_json.unlink()

    # Claves *_ENV / ENV_VAR con secretos literales en .env son rechazadas; punteros válidos permitidos
    dotenv_path = staged_workspace / ".env"
    for env_bad in (
        "WP_PASSWORD_ENV" + "=super_secret_12345",
        "ENV_VAR" + "=super_secret_12345",
    ):
        assert scan_secrets(env_bad), f"scan_secrets missed .env *_ENV/ENV_VAR string: {env_bad!r}"
        dotenv_path.write_text(env_bad + "\n", encoding="utf-8")
        assert scan_secrets(dotenv_path), f"scan_secrets missed .env *_ENV/ENV_VAR file: {env_bad!r}"
        r_env_bad = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
        assert r_env_bad.returncode != 0
        assert "Traceback" not in r_env_bad.stderr

    valid_env_ptr = "ENV_VAR" + "=META_ACCESS_TOKEN"
    assert not scan_secrets(valid_env_ptr)
    dotenv_path.write_text(valid_env_ptr + "\n", encoding="utf-8")
    assert not scan_secrets(dotenv_path)
    r_env_ok = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_env_ok.returncode == 0, r_env_ok.stderr + r_env_ok.stdout
    dotenv_path.unlink()

    # Bytes UTF-8 inválidos en pyproject.toml salen con error limpio sin traceback
    (staged_workspace / "pyproject.toml").write_bytes(b"\xff\xfe[project]\n")
    r_utf8 = run_cli(["validate", "--config-dir", "config"], cwd=staged_workspace)
    assert r_utf8.returncode != 0
    assert "Traceback" not in r_utf8.stderr


@pytest.mark.parametrize("bad_slug", ["../../pwned_outside_outbox", "guia:spinning", "CON"])
def test_t5_e2e_r5_g1_slug_traversal_and_windows_invalid_rejected_everywhere(
    tmp_path: Path, staged_workspace: Path, bad_slug: str
) -> None:
    mutate_json(
        staged_workspace / "data/topic_backlog.json",
        lambda d: {
            **d,
            "topics": [{**d["topics"][0], "slug": bad_slug}, *d["topics"][1:]],
        },
    )

    r_val = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_val.returncode != 0, f"validate accepted unsafe slug {bad_slug!r}"
    assert "Traceback" not in r_val.stderr

    nested_out = tmp_path / "nested" / "outbox"
    r_run = run_cli(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--out-dir",
            str(nested_out),
            "--state-file",
            str(tmp_path / "state.json"),
        ],
        cwd=staged_workspace,
    )
    assert r_run.returncode != 0, f"run-cycle accepted unsafe slug {bad_slug!r}"
    assert "Traceback" not in r_run.stderr
    assert not (tmp_path / "nested" / "pwned_outside_outbox.html").exists()
    assert not (tmp_path / "nested" / "pwned_outside_outbox_infografia.svg").exists()


def test_t5_e2e_r5_g1_cadence_invalid_slot_rejected(staged_workspace: Path) -> None:
    mutate_json(
        staged_workspace / "config/cadence.json",
        lambda d: {**d, "wordpress": {**d["wordpress"], "slot": "../bad_slot"}},
    )
    r_val = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_val.returncode != 0
    assert "Traceback" not in r_val.stderr


def test_t5_e2e_r5_g2_secret_scanner_shadowed_hash_yaml_and_inline_caught(
    staged_workspace: Path,
) -> None:
    # 1. Shadowed .env line-1 #secret + clean line 2
    dotenv_path = staged_workspace / ".env"
    dotenv_path.write_text(
        "WP_APP_PASSWORD" + "=CHANGE_ME_123#RealLeakedSecretOnLine1\n"
        + "WP_APP_PASSWORD" + "=CHANGE_ME_123\n",
        encoding="utf-8",
    )
    r_dup = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_dup.returncode != 0
    assert "Traceback" not in r_dup.stderr
    dotenv_path.unlink()

    # 2. Non-.env YAML #secret without leading space
    yml_path = staged_workspace / "secrets.yml"
    yml_path.write_text("WP_APP_PASSWORD" + ": CHANGE_ME_123#real_secret\n", encoding="utf-8")
    r_yml = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_yml.returncode != 0
    assert "Traceback" not in r_yml.stderr
    yml_path.unlink()

    # 3. Inline mid-line secret assignment in markdown
    notes_path = staged_workspace / "docs" / "notes.md"
    notes_path.write_text(
        "Run: curl -d " + "WP_APP_PASSWORD" + "=RealSecretPassword999 https://x\n",
        encoding="utf-8",
    )
    r_inline = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_inline.returncode != 0
    assert "Traceback" not in r_inline.stderr
    notes_path.unlink()

    # 4. Safe comment with space remains allowed
    dotenv_path.write_text("WP_APP_PASSWORD" + "=CHANGE_ME_123 # comentario seguro\n", encoding="utf-8")
    r_safe = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_safe.returncode == 0, r_safe.stderr + r_safe.stdout


def test_t5_e2e_r5_g3_preflight_validate_rejects_bad_hours_and_http_urls(
    staged_workspace: Path,
) -> None:
    mutate_json(
        staged_workspace / "config/cadence.json",
        lambda d: {**d, "wordpress": {**d["wordpress"], "publish_hour_local": "99:99"}},
    )
    r_hour = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_hour.returncode != 0
    assert "Traceback" not in r_hour.stderr

    # Restore valid cadence and mutate channels public_media_base_url to http://
    mutate_json(
        staged_workspace / "config/cadence.json",
        lambda d: {**d, "wordpress": {**d["wordpress"], "publish_hour_local": "07:30"}},
    )
    mutate_json(
        staged_workspace / "config/channels.example.json",
        lambda d: {
            **d,
            "wordpress": {
                **d["wordpress"],
                "public_media_base_url": "http://clubspinning.online/wp-content/uploads",
            },
        },
    )
    r_media = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_media.returncode != 0
    assert "Traceback" not in r_media.stderr

    # Restore valid channels and mutate studio url_horarios to http://
    mutate_json(
        staged_workspace / "config/channels.example.json",
        lambda d: {
            **d,
            "wordpress": {
                **d["wordpress"],
                "public_media_base_url": "https://clubspinning.online/wp-content/uploads",
            },
        },
    )
    mutate_json(
        staged_workspace / "config/studio.example.json",
        lambda d: {**d, "url_horarios": "http://clubspinning.online/horarios"},
    )
    r_studio = run_cli(["validate", "--config-dir", "config", "--strict-secrets"], cwd=staged_workspace)
    assert r_studio.returncode != 0
    assert "Traceback" not in r_studio.stderr
