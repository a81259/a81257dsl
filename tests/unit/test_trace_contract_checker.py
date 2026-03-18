import pytest

from netidsl.core.operation import Operation
from netidsl.tools.trace_contract import validate_trace_contract


def test_checker_rejects_primitive_without_l3_children() -> None:
    primitive = Operation("OP_QUIET", level="primitive", kernel_id="r0_k0_v0", op_id="p0")
    ops = [primitive]
    with pytest.raises(ValueError, match="missing hardware children"):
        validate_trace_contract(ops)
