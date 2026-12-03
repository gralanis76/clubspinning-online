"""Pruebas del motor de cadencia, idempotencia, rotación de temas y escritura atómica."""

from __future__ import annotations

from datetime import date, timedelta
import json
import os
from pathlib import Path

import pytest

from automation.cadence_engine import (
    CadenceState,
    compute_due_tasks,
    load_state,
    mark_task_executed,
    save_state,
)
from automation.cli import main as cli_main
from automation.config_loader import load_config
from automation.content_generator import load_backlog


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _run_sim_days(start_date: date, days: int, tmp_path: Path) -> tuple[list[date], list[date], dict[str, list[str]]]:
    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    backlog_by_id = {str(t["id"]): t for t in backlog}
    state = CadenceState()
    state_path = tmp_path / "cadence_state.json"

    wp_dates: list[date] = []
    kpi_dates: list[date] = []
    topics_by_slot: dict[str, list[str]] = {}

    for offset in range(days):
        cur = start_date + timedelta(days=offset)
        tasks = compute_due_tasks(
            cur,
            state,
            cfg.cadence,
            backlog,
            channel_filter="all",
            include_kpi=True,
        )
        channels_today = {t.channel for t in tasks}
        assert "ig" in channels_today
        assert "fb" in channels_today

        for task in tasks:
            assert task.status == "due"
            if task.topic_id:
                slot_key = f"{task.channel}:{task.slot}"
                topics_by_slot.setdefault(slot_key, []).append(task.topic_id)
            if task.channel == "wp":
                wp_dates.append(cur)
            elif task.channel == "kpi":
                kpi_dates.append(cur)
            cluster = str(backlog_by_id[task.topic_id]["cluster"]) if task.topic_id else None
            mark_task_executed(state, task, mode="dry_run", topic_cluster=cluster)

        save_state(state_path, state)

    return wp_dates, kpi_dates, topics_by_slot


def test_cadence_7_day_schedule(tmp_path: Path) -> None:
    wp_dates, kpi_dates, _ = _run_sim_days(date(2026, 11, 24), 7, tmp_path)
    assert 2 <= len(wp_dates) <= 3
    for i in range(1, len(wp_dates)):
        delta = (wp_dates[i] - wp_dates[i - 1]).days
        assert 2 <= delta <= 3
    assert len(kpi_dates) == 1


def test_cadence_14_day_interval_invariants(tmp_path: Path) -> None:
    wp_dates, kpi_dates, _ = _run_sim_days(date(2026, 11, 24), 14, tmp_path)
    assert len(wp_dates) >= 4
    for i in range(1, len(wp_dates)):
        delta = (wp_dates[i] - wp_dates[i - 1]).days
        assert 2 <= delta <= 3
    assert len(kpi_dates) == 2
    assert (kpi_dates[1] - kpi_dates[0]).days == 7


def test_idempotency_same_date_rerun_is_noop(tmp_path: Path) -> None:
    out_dir = tmp_path / "outbox"
    state_file = tmp_path / "state" / "cadence_state.json"

    rc1 = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--dry-run",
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
    assert rc1 == 0
    state_after_1 = load_state(state_file)
    keys_count_1 = len(state_after_1.executed_keys)
    assert keys_count_1 > 0
    audit_lines_1 = (out_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(audit_lines_1) == keys_count_1

    # Segunda ejecución en la misma fecha debe ser no-op
    rc2 = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--dry-run",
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
    assert rc2 == 0
    state_after_2 = load_state(state_file)
    assert state_after_2.executed_keys == state_after_1.executed_keys
    assert state_after_2.used_topics_by_channel == state_after_1.used_topics_by_channel
    audit_lines_2 = (out_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(audit_lines_2) == len(audit_lines_1)


def test_idempotency_partial_channel_retry(tmp_path: Path) -> None:
    out_dir = tmp_path / "outbox"
    state_file = tmp_path / "state" / "cadence_state.json"

    rc_ig = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--channel",
            "ig",
            "--dry-run",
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
    assert rc_ig == 0
    state_ig = load_state(state_file)
    ig_keys = [k for k in state_ig.executed_keys if ":ig:" in k]
    assert len(ig_keys) >= 2
    assert not any(":fb:" in k or ":wp:" in k for k in state_ig.executed_keys)

    rc_all = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--channel",
            "all",
            "--dry-run",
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
    assert rc_all == 0
    state_all = load_state(state_file)
    assert any(":fb:" in k for k in state_all.executed_keys)
    assert any(":wp:" in k for k in state_all.executed_keys)
    # IG no se duplicó en audit.jsonl
    audit_entries = [json.loads(line) for line in (out_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    ig_audit = [e for e in audit_entries if e["channel"] == "ig"]
    assert len(ig_audit) == len(ig_keys)


def test_topic_rotation_no_consecutive_duplicates(tmp_path: Path) -> None:
    # 16 días excede los 12 temas para comprobar el reinicio circular limpio sin duplicados consecutivos
    _, _, topics_by_slot = _run_sim_days(date(2026, 11, 24), 16, tmp_path)
    for slot_key, seq in topics_by_slot.items():
        assert len(seq) >= 2, f"Slot {slot_key} tuvo menos de 2 ejecuciones"
        for idx in range(1, len(seq)):
            assert seq[idx] != seq[idx - 1], f"Tema duplicado consecutivo en {slot_key}: {seq}"


def test_atomic_state_write_survives_interrupted_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_file = tmp_path / "cadence_state.json"
    initial = CadenceState(last_wp_post_date="2026-11-20", last_wp_topic_id="spin-001")
    save_state(state_file, initial)
    original_bytes = state_file.read_bytes()

    def _boom(_src: str | os.PathLike[str], _dst: str | os.PathLike[str]) -> None:
        raise OSError("Simulated crash during os.replace")

    monkeypatch.setattr(os, "replace", _boom)
    updated = CadenceState(last_wp_post_date="2026-11-24", last_wp_topic_id="spin-002")
    with pytest.raises(OSError, match="Simulated crash"):
        save_state(state_file, updated)

    # El archivo original permanece intacto y válido
    assert state_file.read_bytes() == original_bytes
    reloaded = load_state(state_file)
    assert reloaded.last_wp_post_date == "2026-11-20"
    assert reloaded.last_wp_topic_id == "spin-001"


@pytest.mark.parametrize("start_day", [date(2026, 11, 23), date(2026, 11, 25), date(2026, 11, 29)])
def test_14_day_fb_covers_full_backlog_without_premature_reset(
    start_day: date, tmp_path: Path
) -> None:
    backlog = load_backlog(PROJECT_ROOT / "data")
    _, _, topics_by_slot = _run_sim_days(start_day, 14, tmp_path)
    fb_seq = topics_by_slot["fb:publicacion_diaria"]
    assert len(fb_seq) == 14
    assert len(set(fb_seq)) == len(backlog)


def test_same_day_wp_retry_reports_skipped_idempotent(tmp_path: Path) -> None:
    cfg = load_config(PROJECT_ROOT / "config")
    backlog = load_backlog(PROJECT_ROOT / "data")
    out_dir = tmp_path / "out_wp_retry"
    state_file = tmp_path / "state_wp_retry.json"

    rc_wp = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--channel",
            "wp",
            "--dry-run",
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
    assert rc_wp == 0

    state = load_state(state_file)
    tasks = compute_due_tasks(date(2026, 11, 24), state, cfg.cadence, backlog, channel_filter="all")
    wp_tasks = [t for t in tasks if t.channel == "wp"]
    assert len(wp_tasks) == 1
    assert wp_tasks[0].status == "skipped_idempotent"
    assert wp_tasks[0].idempotency_key == "2026-11-24:wp:articulo_principal"

    rc_all = cli_main(
        [
            "run-cycle",
            "--date",
            "2026-11-24",
            "--channel",
            "all",
            "--dry-run",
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
    assert rc_all == 0
    audit_entries = [json.loads(line) for line in (out_dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    wp_entries = [e for e in audit_entries if e["channel"] == "wp"]
    assert len(wp_entries) == 1
