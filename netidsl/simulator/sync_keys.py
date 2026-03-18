"""Shared sync-key builders for frontend/simulator contracts."""

from typing import Dict, Optional, Tuple


def hard_event_key(rank: int, core: int, event_type: str, event_id: int) -> Tuple:
    return ("hard_event", int(rank), int(core), str(event_type), int(event_id))


def cross_core_key(rank: int, channel: int, value: int) -> Tuple:
    return ("cross_core", int(rank), int(channel), int(value))


def signal_address_key(params: Dict) -> Optional[Tuple[int, int, str]]:
    sig_owner_pe = _as_int(params.get("sig_owner_pe"))
    sig_offset = _as_int(params.get("sig_offset"))
    sig_addr = _as_int(params.get("sig_addr"))
    if sig_owner_pe is None:
        return None
    if sig_offset is not None:
        return (sig_owner_pe, sig_offset, "offset")
    if sig_addr is not None:
        return (sig_owner_pe, sig_addr, "addr")
    return None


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
