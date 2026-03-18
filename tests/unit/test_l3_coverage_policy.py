"""L2->L3 覆盖策略测试。"""

from __future__ import annotations

import netidsl as nl


def test_signal_wait_until_generates_modeled_hardware_ops():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        nl.signal_wait_until(0x1000, "EQ", 1)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    nl.finalize()

    wait_op = next(op for op in ops if op.op_type == "OP_SIGNAL_WAIT_UNTIL")
    hw_children = [
        op for op in ops
        if op.level == "hardware" and op.parent_op_id == wait_op.op_id
    ]
    assert hw_children, "signal_wait_until 必须有真实 L3 子操作"
    assert any(op.op_type == "OP_SIGNAL_WAIT_CHECK" for op in hw_children)
    assert not any(op.op_type == "OP_SIGNAL_WAIT_UNTIL_PH" for op in ops)
