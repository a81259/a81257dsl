"""putmem_signal_nbi 原语测试"""

import pytest
import netidsl as nl


@pytest.fixture
def setup_context():
    nl.init(rank=0, nranks=2)
    nl._host_context.hw_config.multi_rank_simulation = False
    yield
    nl._host_context.kernels = []


def test_putmem_signal_nbi_records_and_order_set(setup_context):
    src_buf = nl.malloc(64)
    dst_buf = nl.malloc(64)
    sig_buf = nl.malloc(4)

    @nl.kernel
    def test_kernel():
        nl.putmem_signal_nbi(
            dst=dst_buf,
            src=src_buf,
            size=64,
            sig_addr=sig_buf.addr,
            signal=7,
            sig_op='SET',
            pe=1,
            engine='MTE',
        )

    nl.launch_kernel(test_kernel, args=(), aiv_num=1)
    ops = nl._host_context.kernels[0]
    remote_base = 0x11 << 40

    putsig_op = next(op for op in ops if op.op_type == 'OP_PUTMEM_SIGNAL_NBI')
    assert putsig_op.params['dst'] == remote_base + 64
    assert putsig_op.params['src'] == src_buf.addr
    assert putsig_op.params['size'] == 64
    assert putsig_op.params['sig_addr'] == remote_base + 128
    assert putsig_op.params['signal'] == 7
    assert putsig_op.params['sig_op'] == 'SET'
    assert putsig_op.params['pe'] == 1

    putsig_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_PUTMEM_SIGNAL_NBI')
    put_nbi_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_PUT_NBI')
    signal_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_SIGNAL_SET')
    assert putsig_idx < put_nbi_idx < signal_idx


def test_putmem_signal_nbi_records_and_order_add(setup_context):
    src_buf = nl.malloc(32)
    dst_buf = nl.malloc(32)
    sig_buf = nl.malloc(4)

    @nl.kernel
    def test_kernel():
        nl.putmem_signal_nbi(
            dst=dst_buf,
            src=src_buf,
            size=32,
            sig_addr=sig_buf.addr,
            signal=3,
            sig_op='ADD',
            pe=1,
            engine='MTE',
        )

    nl.launch_kernel(test_kernel, args=(), aiv_num=1)
    ops = nl._host_context.kernels[0]

    putsig_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_PUTMEM_SIGNAL_NBI')
    put_nbi_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_PUT_NBI')
    signal_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_SIGNAL_ADD')

    assert putsig_idx < put_nbi_idx < signal_idx


def test_putmem_signal_is_blocking_variant(setup_context):
    src_buf = nl.malloc(64)
    dst_buf = nl.malloc(64)
    sig_buf = nl.malloc(4)

    @nl.kernel
    def test_kernel():
        nl.putmem_signal(
            dst=dst_buf,
            src=src_buf,
            size=64,
            sig_addr=sig_buf.addr,
            signal=9,
            sig_op='SET',
            pe=1,
            engine='MTE',
        )

    nl.launch_kernel(test_kernel, args=(), aiv_num=1)
    ops = nl._host_context.kernels[0]
    op_types = [op.op_type for op in ops]

    assert 'OP_PUTMEM_SIGNAL_NBI' in op_types
    assert 'OP_QUIET' in op_types
    putsig_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_PUTMEM_SIGNAL_NBI')
    quiet_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_QUIET')
    assert putsig_idx < quiet_idx
