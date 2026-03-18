"""计算阶段语义追踪原语。"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from netidsl.core.operation import Operation
from netidsl.device.kernel import get_kernel_context


_REQUIRED_CLAIM_KEYS = (
    "resource",
    "engine",
    "direction",
    "bytes",
    "scope",
    "phase",
)

_LEGACY_CLAIM_KEYS = ("depends_on", "allow_overlap")


def _normalize_claims(resource_claims: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    claims: List[Dict[str, Any]] = []
    for idx, claim in enumerate(resource_claims):
        missing = [k for k in _REQUIRED_CLAIM_KEYS if k not in claim]
        if missing:
            raise ValueError(f"resource_claim missing required keys: {missing}")

        legacy_keys = [k for k in _LEGACY_CLAIM_KEYS if k in claim]
        if legacy_keys:
            raise ValueError(
                "legacy resource_claim fields are not supported: "
                f"{legacy_keys}. Use explicit sync primitives "
                "(SetFlag/WaitFlag, PipeBarrier, SyncAll, CrossCore*) instead."
            )

        claims.append(
            {
                "claim_id": str(claim.get("claim_id", f"claim_{idx}")),
                "resource": str(claim["resource"]),
                "engine": str(claim["engine"]),
                "direction": str(claim["direction"]),
                "bytes": int(claim["bytes"]),
                "scope": str(claim["scope"]),
                "phase": str(claim["phase"]),
                "evidence": claim.get("evidence"),
            }
        )
    return claims


def _norm_direction(direction: str) -> str:
    return str(direction or "").upper().replace(" ", "")


def _claim_hardware_op_type(claim: Dict[str, Any]) -> str:
    """Map claim to concrete hardware op type."""
    resource = str(claim.get("resource", "")).upper()
    direction = _norm_direction(str(claim.get("direction", "")))

    if resource == "MTE2":
        if direction == "GM->UB":
            return "OP_COPY_GM2UB"
        if direction == "GM->L1":
            return "OP_COPY_GM2L1"
    if resource == "MTE3" and direction == "UB->GM":
        return "OP_COPY_UB2GM"
    if resource == "MTE1":
        if direction == "L1->L0":
            return "OP_COPY_L12L0"
        if direction == "L0->L1":
            return "OP_COPY_L02L1"
    if resource in {"PIPE_FIX", "FIXPIPE", "FIX"} and direction == "L0->GM":
        return "OP_FIXPIPE_L0C2GM"
    if resource in {"AIC", "AIV"}:
        return "OP_COMPUTE_STAGE_PH"

    raise ValueError(
        "unsupported resource_claim mapping: "
        f"resource={resource}, direction={direction}. "
        "Supported pairs include: "
        "MTE2(GM->UB, GM->L1), MTE1(L1->L0, L0->L1), MTE3(UB->GM), "
        "PIPE_FIX(L0->GM), AIC/AIV(compute)."
    )


def compute_stage(
    name: str,
    unit: str,
    stage_id: str,
    group_idx: int,
    resource_claims: Iterable[Dict[str, Any]],
    metrics: Optional[Dict[str, Any]] = None,
) -> None:
    """记录计算阶段的资源占用声明。

    设计约束:
    1. compute_stage 仅记录资源占用与数据搬移事实。
    2. 阶段间依赖必须通过显式同步原语表达, 不接受 stage token 依赖。
    """

    ctx = get_kernel_context()
    claims = _normalize_claims(resource_claims)
    metric_map = dict(metrics) if metrics is not None else {}
    primitive_op_id = ctx.alloc_op_id()

    ctx.record_operation(
        Operation(
            op_type="OP_COMPUTE_STAGE",
            level="primitive",
            kernel_id=ctx.kernel_id,
            op_id=primitive_op_id,
            name=name,
            unit=unit,
            stage_id=stage_id,
            group_idx=group_idx,
            resource_claims=claims,
            metrics=metric_map,
            phase=stage_id,
        )
    )

    for claim in claims:
        claim_op_type = _claim_hardware_op_type(claim)
        claim_unit = claim["resource"] if str(claim["resource"]).upper() in {"AIC", "AIV"} else unit
        claim_op = Operation(
            op_type=claim_op_type,
            level="hardware",
            kernel_id=ctx.kernel_id,
            op_id=ctx.alloc_op_id(),
            parent_op_id=primitive_op_id,
            stage_id=stage_id,
            group_idx=group_idx,
            name=name,
            unit=claim_unit,
            claim_id=claim["claim_id"],
            resource=claim["resource"],
            engine=claim["engine"],
            direction=claim["direction"],
            bytes=claim["bytes"],
            size=claim["bytes"],
            scope=claim["scope"],
            phase=claim["phase"],
            evidence=claim["evidence"],
            metrics=metric_map,
        )
        ctx.record_operation(claim_op)
