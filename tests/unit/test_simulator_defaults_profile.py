from __future__ import annotations

from pathlib import Path

import pytest

from netidsl.simulator import defaults as sim_defaults


def _write_override(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_resolve_profile_normalizes_engine_keys(tmp_path: Path):
    _write_override(
        tmp_path / "10-override.toml",
        [
            "[simulation.latency_ns]",
            "mte2 = 333",
            "",
            "[simulation.op_latency_ns]",
            "op_copy_gm2ub = 77",
            "",
            "[simulation.bandwidth_local_gbps]",
            "mte2 = 64.0",
            "",
            "[simulation.bandwidth_remote_gbps]",
            "mte2 = 32.0",
        ],
    )

    profile = sim_defaults.resolve_simulation_profile(config_path=str(tmp_path))
    assert profile["latency_ns"]["MTE2"] == 333
    assert profile["op_latency_ns"]["OP_COPY_GM2UB"] == 77
    assert profile["bandwidth_local_gbps"]["MTE2"] == 64.0
    assert profile["bandwidth_remote_gbps"]["MTE2"] == 32.0


def test_resolve_profile_rejects_invalid_numeric_values(tmp_path: Path):
    _write_override(
        tmp_path / "10-invalid.toml",
        [
            "[simulation]",
            "minimum_duration_ns = -1",
        ],
    )

    with pytest.raises(ValueError, match="minimum_duration_ns"):
        sim_defaults.resolve_simulation_profile(config_path=str(tmp_path))


def test_default_timing_cfg_missing_is_not_silent(monkeypatch, tmp_path: Path):
    missing = tmp_path / "missing-default.toml"
    monkeypatch.setattr(sim_defaults, "SIMULATION_TIMING_CONFIG", missing)
    with pytest.raises(FileNotFoundError, match="Missing simulator default timing config"):
        sim_defaults._load_default_simulation_cfg()
