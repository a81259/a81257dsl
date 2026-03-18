"""L3 默认占位命名规则测试。"""

from __future__ import annotations

import netidsl as nl
from netidsl.core.operation import Operation
from netidsl.device.decomposition_policy import default_l3_placeholder_op_type
from netidsl.device.kernel import get_kernel_context


def test_default_placeholder_name_is_primitive_suffix_ph():
    assert default_l3_placeholder_op_type("OP_FOO") == "OP_FOO_PH"
    assert default_l3_placeholder_op_type("OP_BAR_BAZ") == "OP_BAR_BAZ_PH"


def test_default_placeholder_name_is_idempotent():
    assert default_l3_placeholder_op_type("OP_FOO_PH") == "OP_FOO_PH"


def test_unmodeled_primitive_auto_generates_ph_hardware_op():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        ctx = get_kernel_context()
        ctx.record_operation(Operation(op_type="OP_CUSTOM_UNMODELED", level="primitive", kernel_id=ctx.kernel_id))

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    nl.finalize()

    primitive = next(op for op in ops if op.op_type == "OP_CUSTOM_UNMODELED" and op.level == "primitive")
    placeholders = [
        op for op in ops
        if op.level == "hardware"
        and op.parent_op_id == primitive.op_id
        and op.op_type == "OP_CUSTOM_UNMODELED_PH"
    ]
    assert placeholders, "unmodeled primitive should auto-generate *_PH hardware op"
    assert placeholders[0].model_status == "placeholder"
