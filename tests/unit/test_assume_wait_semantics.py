"""assume 驱动 wait/check 语义测试。"""

import pytest

import netidsl as nl


@pytest.fixture
def setup_context():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)
    yield
    nl._host_context.kernels = []


def test_signal_wait_until_requires_assume_in_strict_mode(setup_context):
    """严格模式下, wait 必须显式提供 assume 信息。"""
    flag = nl.malloc(8)
    nl.config_hardware(wait_assume_strict=True)

    @nl.kernel
    def k():
        nl.signal_wait_until(flag.addr, "EQ", 1, max_spins=2)

    with pytest.raises(ValueError, match="assume"):
        nl.launch_kernel(k, args=(), aiv_num=1)


def test_signal_wait_until_records_assume_fields(setup_context):
    """提供 assume 后, OP_SIGNAL_WAIT_CHECK 必须保留 assume 可追溯字段。"""
    flag = nl.malloc(8)
    nl.config_hardware(wait_assume_strict=True)

    @nl.kernel
    def k():
        nl.signal_wait_until(
            flag.addr,
            "GE",
            3,
            max_spins=8,
            assume_satisfied=True,
            assume_value=3,
            assume_spins=2,
            assume_source="user",
        )

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    wait_op = next(op for op in ops if op.op_type == "OP_SIGNAL_WAIT_UNTIL")
    wait_check = next(
        op for op in ops
        if op.op_type == "OP_SIGNAL_WAIT_CHECK" and op.parent_op_id == wait_op.op_id
    )

    assert wait_check.params["assume_satisfied"] is True
    assert wait_check.params["assume_value"] == 3
    assert wait_check.params["assume_spins"] == 2
    assert wait_check.params["assume_source"] == "user"
