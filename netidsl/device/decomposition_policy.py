"""L2->L3 覆盖策略。

策略目标：
1. L2 primitive 必须语义完整。
2. L3 若未建模，必须显式产出占位硬件操作，避免 silent gap。
3. 未建模 L3 的默认命名统一为: ``<primitive_op_type>_PH``。
"""

from __future__ import annotations

from typing import Dict, Tuple

from netidsl.core.operation import Operation

Policy = Tuple[str, str]
_DEFAULT_L3_PLACEHOLDER_SUFFIX = "_PH"


_PRIMITIVE_POLICIES: Dict[str, Policy] = {
    # full: 应有可追溯 L3；若缺失视为模型缺口
    "OP_PUT_NBI": ("full", "PUT_NBI requires decomposed hardware ops."),
    # delegated: 当前 primitive 只是语义包装, 由内部调用的 primitive 负责产出 L3。
    "OP_SEGMENTED_PEER_COPY": (
        "delegated",
        "Segmented peer copy delegates concrete L3 ops to nested get/put primitives.",
    ),
    "OP_PUTMEM_SIGNAL_NBI": (
        "delegated",
        "PUTMEM_SIGNAL_NBI delegates concrete L3 ops to nested put_nbi + signal primitives.",
    ),
    "OP_GET_NBI": ("full", "GET_NBI requires decomposed hardware ops."),
    "OP_QUIET": ("full", "QUIET requires explicit completion hardware ops."),
    # placeholder: 当前不提供完整 L3，但必须显式标注缺口
    "OP_SIGNAL_SET": ("full", "Signal set must emit concrete load/store hardware ops."),
    "OP_SIGNAL_ADD": ("full", "Signal add must emit concrete read-modify-write hardware ops."),
    "OP_SIGNAL_FETCH": ("full", "Signal fetch must emit concrete load hardware ops."),
    "OP_SIGNAL_WAIT_UNTIL": ("full", "Signal wait must emit concrete polling hardware ops."),
    "OP_WAIT_UNTIL": ("full", "Wait-until must emit concrete polling hardware ops."),
    "OP_TEST": ("full", "Test must emit concrete polling hardware ops."),
    "OP_BARRIER_CORE": ("full", "Barrier-core must emit concrete SyncAll hardware ops."),
    "OP_BARRIER": ("full", "Cross-PE barrier must emit concrete notify/wait hardware ops."),
    "OP_BARRIER_TEAM": ("full", "Team barrier must emit concrete notify/wait hardware ops."),
    "OP_SYNC_ALL": ("full", "SyncAll must emit concrete SyncAll hardware ops."),
    "OP_SYNC_TEAM": ("full", "Team sync must emit concrete SyncAll hardware ops."),
    "OP_SDMA_PUT_NBI": ("full", "Explicit SDMA put has concrete hardware post-send."),
    "OP_SDMA_GET_NBI": ("full", "Explicit SDMA get has concrete hardware post-send."),
    "OP_SDMA_QUIET": ("full", "Explicit SDMA quiet has concrete barrier/flush ops."),
    "OP_ROCE_PUT_NBI": ("full", "Explicit RDMA put has concrete post-send ops."),
    "OP_ROCE_GET_NBI": ("full", "Explicit RDMA get has concrete post-send ops."),
    "OP_HANDLE_WAIT": ("full", "Handle wait has concrete RDMA CQ polling."),
    "OP_CROSS_CORE_SET_FLAG": ("full", "Cross-core set-flag must emit AscendC set-flag hardware op."),
    "OP_CROSS_CORE_WAIT_FLAG": ("full", "Cross-core wait-flag must emit AscendC wait-flag hardware op."),
    "OP_COMPUTE_STAGE": ("full", "Compute stage must emit concrete resource-claim hardware ops."),
    "OP_CROSS_RANK_SYNC": (
        "delegated",
        "Cross-rank sync delegates concrete L3 ops to nested gm_store/cache/signal primitives.",
    ),
    "OP_GM_STORE": ("full", "GM store primitive must emit concrete hardware store op."),
    "OP_GM_LOAD": ("full", "GM load primitive must emit concrete hardware load op."),
}


def get_primitive_policy(op: Operation) -> Policy:
    """返回 primitive 对应的覆盖策略。"""
    return _PRIMITIVE_POLICIES.get(
        op.op_type,
        ("placeholder", f"No L3 policy registered for primitive {op.op_type}."),
    )


def default_l3_placeholder_op_type(primitive_op_type: str) -> str:
    """未建模 L3 的默认占位命名。

    规则:
    - primitive `OP_X` -> hardware placeholder `OP_X_PH`
    - 若已带 `_PH`, 保持不变（幂等）
    """
    op_type = str(primitive_op_type)
    if op_type.endswith(_DEFAULT_L3_PLACEHOLDER_SUFFIX):
        return op_type
    return f"{op_type}{_DEFAULT_L3_PLACEHOLDER_SUFFIX}"
