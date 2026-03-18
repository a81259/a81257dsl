"""Duration estimation helpers."""

from typing import Dict, Optional

from netidsl.simulator.defaults import (
    ADDRESS_SHIFT,
    BANDWIDTH_LOCAL_GBPS,
    BANDWIDTH_REMOTE_GBPS,
    GLOBAL_PREFIX_BASE,
    LATENCY_NS,
    MINIMUM_DURATION_NS,
    OP_LATENCY_NS,
    gbps_to_bytes_per_ns,
)


def _as_int(v: object) -> Optional[int]:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        try:
            return int(v, 0)
        except ValueError:
            return None
    return None


def _owner_pe_from_addr(addr: int, timing_profile: Optional[Dict] = None) -> int:
    """Resolve owner rank from globally-addressed symmetric GM address."""
    addressing = {}
    if isinstance(timing_profile, dict):
        addressing = timing_profile.get("addressing", {}) or {}
    shift = int(addressing.get("addr_shift", ADDRESS_SHIFT))
    base = int(addressing.get("global_prefix_base", GLOBAL_PREFIX_BASE))

    prefix = int(addr) >> shift
    if prefix >= base:
        return prefix - base
    if prefix <= 0:
        return 0
    return prefix


def _copy_gm_addr(op_type: str, event: Dict) -> Optional[int]:
    """Return GM-side address used by copy op."""
    params = event.get("params", {}) if isinstance(event.get("params", {}), dict) else {}
    if op_type == "OP_COPY_GM2UB":
        return _as_int(params.get("src"))
    if op_type == "OP_COPY_UB2GM":
        return _as_int(params.get("dst"))
    if op_type == "OP_FIXPIPE_L0C2GM":
        return _as_int(params.get("dst"))
    return None


def _infer_locality(engine: str, op_type: str, event: Optional[Dict], timing_profile: Optional[Dict] = None) -> str:
    """Infer transfer locality: local or remote."""
    if not event:
        return "local"

    # Address-first rule for copy ops:
    # - OP_COPY_GM2UB uses src GM address
    # - OP_COPY_UB2GM uses dst GM address
    if op_type in {"OP_COPY_GM2UB", "OP_COPY_UB2GM", "OP_FIXPIPE_L0C2GM"}:
        rank = _as_int(event.get("rank"))
        gm_addr = _copy_gm_addr(op_type, event)
        if rank is not None and gm_addr is not None:
            owner_pe = _owner_pe_from_addr(gm_addr, timing_profile=timing_profile)
            return "remote" if owner_pe != rank else "local"

    remote_pe = _as_int(event.get("remote_pe"))
    rank = _as_int(event.get("rank"))
    if remote_pe is not None and rank is not None and remote_pe != rank:
        return "remote"

    # Non-copy EVENT/PIPE ops are treated as local timing.
    if engine in {"EVENT", "PIPE"}:
        return "local"
    return "local"


def _profile_map(profile: Optional[Dict], key: str, defaults: Dict) -> Dict:
    merged = dict(defaults)
    if isinstance(profile, dict):
        override = profile.get(key)
        if isinstance(override, dict):
            for raw_key, raw_value in override.items():
                merged[str(raw_key).strip().upper()] = raw_value
    return merged


def estimate_duration_ns(
    engine: str,
    op_type: str,
    size: int = 0,
    event: Optional[Dict] = None,
    timing_profile: Optional[Dict] = None,
) -> int:
    """Estimate operation duration in nanoseconds."""
    normalized_engine = str(engine).strip().upper()
    normalized_op_type = str(op_type).strip().upper()
    latency_ns = _profile_map(timing_profile, "latency_ns", LATENCY_NS)
    op_latency_ns = _profile_map(timing_profile, "op_latency_ns", OP_LATENCY_NS)
    bandwidth_local_gbps = _profile_map(timing_profile, "bandwidth_local_gbps", BANDWIDTH_LOCAL_GBPS)
    bandwidth_remote_gbps = _profile_map(timing_profile, "bandwidth_remote_gbps", BANDWIDTH_REMOTE_GBPS)

    base = op_latency_ns.get(normalized_op_type, latency_ns.get(normalized_engine, latency_ns.get("OTHER", 100)))
    locality = _infer_locality(normalized_engine, normalized_op_type, event, timing_profile=timing_profile)
    if locality == "remote":
        bw_gbps = float(bandwidth_remote_gbps.get(normalized_engine, bandwidth_remote_gbps.get("OTHER", 1.0)))
    else:
        bw_gbps = float(bandwidth_local_gbps.get(normalized_engine, bandwidth_local_gbps.get("OTHER", 1.0)))
    bw_bytes_per_ns = gbps_to_bytes_per_ns(max(1e-9, bw_gbps))
    transfer = int(max(0, int(size or 0)) / bw_bytes_per_ns) if size else 0
    min_duration = int(
        (timing_profile or {}).get("minimum_duration_ns", MINIMUM_DURATION_NS)
        if isinstance(timing_profile, dict)
        else MINIMUM_DURATION_NS
    )
    if min_duration < 1:
        raise ValueError("minimum_duration_ns must be >= 1")
    return max(min_duration, int(base + transfer))
