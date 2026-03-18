"""L2/L3 trace contract checks."""

from __future__ import annotations

from typing import List

from netidsl.core.operation import Operation
from netidsl.device.decomposition_policy import get_primitive_policy


def validate_trace_contract(ops: List[Operation]) -> None:
    """Validate that each modeled primitive has at least one hardware child."""
    by_parent = {}
    for op in ops:
        if op.level == "hardware" and op.parent_op_id:
            by_parent.setdefault(op.parent_op_id, []).append(op)

    for op in ops:
        if op.level != "primitive" or not op.op_id:
            continue
        mode, _ = get_primitive_policy(op)
        if mode == "delegated":
            continue
        if not by_parent.get(op.op_id):
            raise ValueError(f"primitive {op.op_type} missing hardware children: {op.op_id}")

