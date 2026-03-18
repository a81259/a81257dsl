"""Default simulation constants loaded from TOML config."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Dict, Mapping

from netidsl.core.config_loader import load_config


SIMULATION_TIMING_CONFIG = Path(__file__).with_name("30-simulation-timing.toml")


def _as_dict(value: object) -> Dict:
    return dict(value) if isinstance(value, dict) else {}


def _normalize_key(raw_key: object, field: str) -> str:
    key = str(raw_key).strip().upper()
    if not key:
        raise ValueError(f"{field} contains empty key")
    return key


def _parse_int(name: str, value: object, *, minimum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be an integer, got {value!r}") from exc
    if parsed < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {parsed}")
    return parsed


def _parse_float(name: str, value: object, *, minimum: float, strictly_positive: bool) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a float, got {value!r}") from exc
    if strictly_positive and parsed <= minimum:
        raise ValueError(f"{name} must be > {minimum}, got {parsed}")
    if not strictly_positive and parsed < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {parsed}")
    return parsed


def _parse_numeric_map(
    field: str,
    value: object,
    *,
    value_type: str,
    minimum: float,
    strictly_positive: bool = False,
) -> Dict:
    raw = _as_dict(value)
    if value is not None and not isinstance(value, dict):
        raise ValueError(f"{field} must be a table/map")

    parsed: Dict[str, float] = {}
    for raw_key, raw_value in raw.items():
        key = _normalize_key(raw_key, field)
        if value_type == "int":
            parsed[key] = _parse_int(f"{field}.{key}", raw_value, minimum=int(minimum))
        else:
            parsed[key] = _parse_float(
                f"{field}.{key}",
                raw_value,
                minimum=minimum,
                strictly_positive=strictly_positive,
            )
    return parsed


def _merge_numeric_map(
    base: Mapping,
    override: object,
    *,
    field: str,
    value_type: str,
    minimum: float,
    strictly_positive: bool = False,
) -> Dict:
    merged: Dict = dict(base)
    parsed_override = _parse_numeric_map(
        field,
        override,
        value_type=value_type,
        minimum=minimum,
        strictly_positive=strictly_positive,
    )
    merged.update(parsed_override)
    return merged


def gbps_to_bytes_per_ns(gbps: float) -> float:
    """Convert Gbps (10^9 bit/s) to bytes/ns."""
    return float(gbps) / 8.0


def _load_default_simulation_cfg() -> Dict:
    if not SIMULATION_TIMING_CONFIG.exists():
        raise FileNotFoundError(
            "Missing simulator default timing config: {0}".format(SIMULATION_TIMING_CONFIG)
        )
    with SIMULATION_TIMING_CONFIG.open("rb") as f:
        raw = tomllib.load(f)
    if not isinstance(raw, dict):
        raise ValueError("Default timing config root must be a TOML table.")
    simulation = raw.get("simulation", {})
    if not isinstance(simulation, dict):
        raise ValueError("[simulation] must be a TOML table.")
    return _as_dict(simulation)


_SIM_CFG = _load_default_simulation_cfg()

LATENCY_NS = _parse_numeric_map("latency_ns", _SIM_CFG.get("latency_ns"), value_type="int", minimum=0)
OP_LATENCY_NS = _parse_numeric_map("op_latency_ns", _SIM_CFG.get("op_latency_ns"), value_type="int", minimum=0)
BANDWIDTH_LOCAL_GBPS = _parse_numeric_map(
    "bandwidth_local_gbps",
    _SIM_CFG.get("bandwidth_local_gbps"),
    value_type="float",
    minimum=0.0,
    strictly_positive=True,
)
BANDWIDTH_REMOTE_GBPS = _parse_numeric_map(
    "bandwidth_remote_gbps",
    _SIM_CFG.get("bandwidth_remote_gbps"),
    value_type="float",
    minimum=0.0,
    strictly_positive=True,
)
if "OTHER" not in LATENCY_NS:
    raise ValueError("latency_ns.OTHER is required in default simulation timing config.")
if "OTHER" not in BANDWIDTH_LOCAL_GBPS:
    raise ValueError("bandwidth_local_gbps.OTHER is required in default simulation timing config.")
if "OTHER" not in BANDWIDTH_REMOTE_GBPS:
    raise ValueError("bandwidth_remote_gbps.OTHER is required in default simulation timing config.")

ADDRESS_SHIFT = 40
GLOBAL_PREFIX_BASE = 16
MINIMUM_DURATION_NS = _parse_int(
    "minimum_duration_ns",
    _SIM_CFG.get("minimum_duration_ns", 1),
    minimum=1,
)


def _merge_map(base: Mapping, override: object) -> Dict:
    merged = dict(base)
    if isinstance(override, dict):
        merged.update(override)
    return merged


def resolve_simulation_profile(config_path: str | None = None) -> Dict:
    """Build simulation profile by overlaying optional runtime config."""
    simulation = dict(_SIM_CFG)
    addressing = {
        "addr_shift": ADDRESS_SHIFT,
        "global_prefix_base": GLOBAL_PREFIX_BASE,
    }
    if config_path:
        cfg = load_config(config_path)
        simulation = _merge_map(simulation, cfg.get("simulation"))
    addressing = _merge_map(addressing, simulation.get("addressing"))

    profile = {
        "latency_ns": _merge_numeric_map(
            LATENCY_NS,
            simulation.get("latency_ns"),
            field="latency_ns",
            value_type="int",
            minimum=0,
        ),
        "op_latency_ns": _merge_numeric_map(
            OP_LATENCY_NS,
            simulation.get("op_latency_ns"),
            field="op_latency_ns",
            value_type="int",
            minimum=0,
        ),
        "bandwidth_local_gbps": _merge_numeric_map(
            BANDWIDTH_LOCAL_GBPS,
            simulation.get("bandwidth_local_gbps"),
            field="bandwidth_local_gbps",
            value_type="float",
            minimum=0.0,
            strictly_positive=True,
        ),
        "bandwidth_remote_gbps": _merge_numeric_map(
            BANDWIDTH_REMOTE_GBPS,
            simulation.get("bandwidth_remote_gbps"),
            field="bandwidth_remote_gbps",
            value_type="float",
            minimum=0.0,
            strictly_positive=True,
        ),
        "minimum_duration_ns": _parse_int(
            "minimum_duration_ns",
            simulation.get("minimum_duration_ns", MINIMUM_DURATION_NS),
            minimum=1,
        ),
        "addressing": {
            "addr_shift": _parse_int(
                "addressing.addr_shift",
                addressing.get("addr_shift", ADDRESS_SHIFT),
                minimum=1,
            ),
            "global_prefix_base": _parse_int(
                "addressing.global_prefix_base",
                addressing.get("global_prefix_base", GLOBAL_PREFIX_BASE),
                minimum=0,
            ),
        },
    }
    return profile
