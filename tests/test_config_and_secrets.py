"""Pruebas de configuración externalizada, .env, precedencia y escaneo/redacción de secretos."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tomllib

import pytest

from automation.config_loader import (
    ConfigError,
    SecretInConfigError,
    load_config,
    parse_dotenv,
    resolve_env,
)
from automation.publishers import collect_known_secrets, redact_data, redact_text
from automation.validators import scan_workspace_secrets, validate_workspace


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _copy_workspace_configs(tmp_path: Path) -> tuple[Path, Path]:
    cfg_dst = tmp_path / "config"
    shutil.copytree(PROJECT_ROOT / "config", cfg_dst)
    shutil.copy2(PROJECT_ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    return tmp_path, cfg_dst


def test_workspace_configs_and_pyproject_valid() -> None:
    pyproject_data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8-sig"))
    assert pyproject_data["project"]["dependencies"] == []

    cfg = load_config(PROJECT_ROOT / "config", dotenv_path=PROJECT_ROOT / ".env.example")
    assert cfg.studio.nombre
    assert cfg.studio.ciudad
    assert cfg.studio.colonia
    assert cfg.studio.direccion
    assert cfg.studio.horario
    assert cfg.studio.url_reservas.startswith("https://")
    assert cfg.studio.whatsapp_e164.startswith("+")
    assert cfg.studio.utm_defaults
    assert len(cfg.studio.hashtags_locales) >= 4
    assert "PRUEBA" in cfg.studio.palabras_clave_dm

    assert cfg.cadence.wp_min_interval_days == 2
    assert cfg.cadence.wp_max_interval_days == 3

    backlog = json.loads((PROJECT_ROOT / "data" / "topic_backlog.json").read_text(encoding="utf-8-sig"))
    assert len(backlog["topics"]) >= 10


def test_channels_https_and_graph_version(tmp_path: Path) -> None:
    _, cfg_dir = _copy_workspace_configs(tmp_path)
    channels_path = cfg_dir / "channels.example.json"
    raw_channels = json.loads(channels_path.read_text(encoding="utf-8-sig"))

    # Validar nombres de variables de entorno en ejemplo productivo
    assert raw_channels["wordpress"]["base_url"] == "https://clubspinning.online"
    assert raw_channels["meta"]["graph_api_version"] == "v25.0"

    # Mutación 1: http:// no seguro en WordPress
    bad_http = json.loads(json.dumps(raw_channels))
    bad_http["wordpress"]["base_url"] = "http://clubspinning.online"
    channels_path.write_text(json.dumps(bad_http), encoding="utf-8")
    with pytest.raises(ConfigError, match="HTTPS"):
        load_config(cfg_dir)

    # Mutación 2: versión obsoleta de Meta Graph API (< v22.0)
    bad_ver = json.loads(json.dumps(raw_channels))
    bad_ver["meta"]["graph_api_version"] = "v18.0"
    channels_path.write_text(json.dumps(bad_ver), encoding="utf-8")
    with pytest.raises(ConfigError, match="obsoleta"):
        load_config(cfg_dir)

    # Mutación 3: versión malformada
    bad_fmt = json.loads(json.dumps(raw_channels))
    bad_fmt["meta"]["graph_api_version"] = "invalid"
    channels_path.write_text(json.dumps(bad_fmt), encoding="utf-8")
    with pytest.raises(ConfigError, match="inválida"):
        load_config(cfg_dir)


def test_dotenv_parsing_and_environ_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dotenv_file = tmp_path / ".env"
    content = (
        "# Comentario inicial\n"
        "\n"
        'WP_USERNAME="club_admin"\n'
        'QUOTED_TRAILING="hello=world # inside" # trailing comment\n'
        "SINGLE_TRAILING='abc=xyz # inside' # trailing single\n"
        'ESCAPED_TRAILING="say \\"hi\\" # ok" # comment\n'
        "META_ACCESS_TOKEN=abc=123== # comentario inline\n"
        "ALLOW_LIVE_PUBLISH=false\n"
    )
    # Escribir con BOM UTF-8 (utf-8-sig) como ocurre al guardar en Windows
    dotenv_file.write_bytes(b"\xef\xbb\xbf" + content.encode("utf-8"))

    parsed = parse_dotenv(dotenv_file)
    assert parsed["WP_USERNAME"] == "club_admin"
    assert parsed["QUOTED_TRAILING"] == "hello=world # inside"
    assert parsed["SINGLE_TRAILING"] == "abc=xyz # inside"
    assert parsed["ESCAPED_TRAILING"] == 'say "hi" # ok'
    assert parsed["META_ACCESS_TOKEN"] == "abc=123=="
    assert parsed["ALLOW_LIVE_PUBLISH"] == "false"

    bad_dotenv = tmp_path / ".env.bad"
    bad_dotenv.write_text('BAD="hello" garbage\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="comilla de cierre"):
        parse_dotenv(bad_dotenv)

    monkeypatch.setenv("WP_USERNAME", "env_override")
    resolved = resolve_env(dotenv_file)
    assert resolved["WP_USERNAME"] == "env_override"
    assert resolved["META_ACCESS_TOKEN"] == "abc=123=="


def test_validate_rejects_malformed_json_and_toml(tmp_path: Path) -> None:
    ws, cfg_dir = _copy_workspace_configs(tmp_path)
    shutil.copytree(PROJECT_ROOT / "data", ws / "data")
    shutil.copytree(PROJECT_ROOT / "templates", ws / "templates")
    shutil.copytree(PROJECT_ROOT / "automation", ws / "automation")

    (cfg_dir / "cadence.json").write_text("{bad json", encoding="utf-8")
    report_json = validate_workspace(ws, config_dir=cfg_dir)
    assert not report_json.passed
    assert any("toml_and_configs" in err for err in report_json.errors)

    # Restaurar cadence y corromper pyproject.toml
    shutil.copy2(PROJECT_ROOT / "config" / "cadence.json", cfg_dir / "cadence.json")
    (ws / "pyproject.toml").write_text("[broken", encoding="utf-8")
    report_toml = validate_workspace(ws, config_dir=cfg_dir)
    assert not report_toml.passed
    assert any("toml_and_configs" in err for err in report_toml.errors)


def test_secret_scanner_passes_clean_workspace_and_env_example() -> None:
    res = scan_workspace_secrets(PROJECT_ROOT, strict=True)
    assert res.passed, res.details


@pytest.mark.parametrize(
    ("filename", "body"),
    [
        ("leak.md", "token: " + "EAA" + "BsbCS1iHgBA1234567890abcdef"),
        ("leak.json", '{"api": "' + "sk-" + "proj-1234567890abcdefghijklmnop" + '"}'),
        ("leak.txt", "-----BEGIN " + "PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQE\n"),
        ("leak.env.local", "WP_APP_PASSWORD=" + "realpass1234" + "\n"),
    ],
)
def test_secret_scanner_catches_synthetic_leaks(tmp_path: Path, filename: str, body: str) -> None:
    (tmp_path / filename).write_text(body, encoding="utf-8")
    res = scan_workspace_secrets(tmp_path, strict=True)
    assert not res.passed


def test_secret_in_channels_env_field_rejected(tmp_path: Path) -> None:
    _, cfg_dir = _copy_workspace_configs(tmp_path)
    ch_path = cfg_dir / "channels.example.json"
    bad = json.loads(ch_path.read_text(encoding="utf-8-sig"))
    bad["meta"]["access_token_env"] = "EAA" + "BsbCS1iHgBA1234567890abcdef"
    ch_path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(SecretInConfigError):
        load_config(cfg_dir)


def test_redaction_strips_secrets_from_logs() -> None:
    fake_wp_pass = "SuperSecretWpPass987!"
    fake_meta_tok = "EAA" + "BsbCS1iHgBA998877665544332211"
    payload = {
        "headers": {
            "Authorization": f"Basic {fake_wp_pass}",
            "X-Meta-Token": fake_meta_tok,
        },
        "nested": {"password": fake_wp_pass, "note": f"Token usado: {fake_meta_tok}"},
    }
    redacted = redact_data(payload, known_secrets=[fake_wp_pass, fake_meta_tok])
    serialized = json.dumps(redacted)
    assert fake_wp_pass not in serialized
    assert fake_meta_tok not in serialized
    assert "***REDACTED***" in serialized

    text_redacted = redact_text(f"Bearer {fake_meta_tok} pass={fake_wp_pass}", [fake_wp_pass, fake_meta_tok])
    assert fake_wp_pass not in text_redacted
    assert fake_meta_tok not in text_redacted


def test_short_wp_username_not_redacted_in_prose_or_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WP_USERNAME", "club")
    monkeypatch.setenv("WP_APP_PASSWORD", "SecretAppPass999")
    monkeypatch.setenv("META_ACCESS_TOKEN", "EAA" + "SecretTokenValue1234567890")
    cfg = load_config(PROJECT_ROOT / "config", dotenv_path=PROJECT_ROOT / ".env.example")
    secrets = collect_known_secrets(cfg)
    assert "club" not in secrets
    assert "SecretAppPass999" in secrets
    assert ("EAA" + "SecretTokenValue1234567890") in secrets

    payload = {
        "headers": {"Authorization": "Basic " + "Y2x1YjpTZWNyZXRBcHBQYXNzOTk5"},
        "url": "https://clubspinning.online/wp-json/wp/v2/posts",
        "copy": "Bienvenido al club de spinning en Del Valle",
    }
    cleaned = redact_data(payload, secrets)
    assert cleaned["headers"]["Authorization"] == "***REDACTED***"
    assert cleaned["url"] == "https://clubspinning.online/wp-json/wp/v2/posts"
    assert cleaned["copy"] == "Bienvenido al club de spinning en Del Valle"
