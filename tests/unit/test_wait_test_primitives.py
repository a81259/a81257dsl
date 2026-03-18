"""wait_until / test 原语测试。"""

import pytest
import netidsl as nl


@pytest.fixture
def setup_context():
    nl.init(rank=0, nranks=2)
    nl._host_context.hw_config.multi_rank_simulation = False
    yield
    nl._host_context.kernels = []


def test_wait_until_records_primitive(setup_context):
    addr = nl.malloc(4)

    @nl.kernel
    def k():
        nl.wait_until(addr.addr, 'EQ', 1)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    wait_op = next(op for op in ops if op.op_type == 'OP_WAIT_UNTIL')
    assert wait_op.params['addr'] == addr.addr
    assert wait_op.params['cmp'] == 'EQ'
    assert wait_op.params['cmp_val'] == 1


def test_test_returns_bool_and_records_primitive(setup_context):
    addr = nl.malloc(4)
    result = {'v': None}

    @nl.kernel
    def k():
        result['v'] = nl.test(addr.addr, 'GE', 0)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    test_op = next(op for op in ops if op.op_type == 'OP_TEST')
    assert isinstance(result['v'], bool)
    assert test_op.params['addr'] == addr.addr
    assert test_op.params['cmp'] == 'GE'
    assert test_op.params['cmp_val'] == 0
