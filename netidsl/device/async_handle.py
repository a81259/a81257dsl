"""Async handle for scoped completion."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AsyncHandle:
    handle_id: str
    engine: str
    pe: int
    qp_idx: int = 0
