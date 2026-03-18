"""前端参数合法性校验。"""

from __future__ import annotations


VALID_CMP = {"EQ", "NE", "LT", "LE", "GT", "GE"}


def validate_size(size: int) -> None:
    if int(size) <= 0:
        raise ValueError(f"size must be > 0, got {size}")


def validate_pe(pe: int, nranks: int) -> None:
    if int(pe) < 0 or int(pe) >= int(nranks):
        raise ValueError(f"pe out of range: pe={pe}, nranks={nranks}")


def validate_cmp(cmp: str) -> str:
    op = str(cmp).upper()
    if op not in VALID_CMP:
        raise ValueError(f"Unsupported comparator: {cmp}")
    return op
