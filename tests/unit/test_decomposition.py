"""当前实现的操作粒度与分解行为测试。"""

import pytest
import netidsl as nl


@pytest.fixture
def setup_context():
    """初始化单 rank 执行环境。"""
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)
    yield
    nl.finalize()


def test_put_nbi_mte_is_decomposed_to_pipeline_ops(setup_context):
    """MTE put_nbi 会分解为 copy + flag/wait 流水线操作。"""
    nl.config_hardware(ub_dma_max_size=256)

    src = nl.malloc(1024)
    dst = nl.malloc(1024)

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.put_nbi(dst_buf, src_buf, 512, pe=1, engine='MTE')

    ops = nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)
    op_types = [op.op_type for op in ops]

    assert 'OP_COPY_GM2UB' in op_types
    assert 'OP_COPY_UB2GM' in op_types
    assert 'OP_SET_FLAG' in op_types
    assert 'OP_WAIT_FLAG' in op_types


def test_get_nbi_mte_is_decomposed_to_pipeline_ops(setup_context):
    """MTE get_nbi 也会分解为 copy + flag/wait。"""
    nl.config_hardware(ub_dma_max_size=256)

    src = nl.malloc(1024)
    dst = nl.malloc(1024)

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.get_nbi(dst_buf, src_buf, 512, pe=1, engine='MTE')

    ops = nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)
    op_types = [op.op_type for op in ops]

    assert 'OP_COPY_GM2UB' in op_types
    assert 'OP_COPY_UB2GM' in op_types
    assert 'OP_SET_FLAG' in op_types
    assert 'OP_WAIT_FLAG' in op_types


def test_put_blocking_adds_quiet_and_flush(setup_context):
    """put = put_nbi + quiet，quiet 会记录 pipe barrier/cache flush/quiet。"""
    src = nl.malloc(1024)
    dst = nl.malloc(1024)

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.put(dst_buf, src_buf, 256, pe=1, engine='MTE')

    ops = nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)
    op_types = [op.op_type for op in ops]

    assert 'OP_PIPE_BARRIER' in op_types
    assert 'OP_CACHE_FLUSH' in op_types
    assert 'OP_QUIET' in op_types
    assert op_types[0] == 'OP_KERNEL_START'
    assert op_types[-1] == 'OP_KERNEL_END'


def test_fence_records_pipe_barrier(setup_context):
    """fence 当前语义为 pipe_barrier。"""

    @nl.kernel
    def test_kernel():
        nl.fence()

    ops = nl.launch_kernel(test_kernel, args=(), aiv_num=1)
    assert [op.op_type for op in ops] == ['OP_KERNEL_START', 'OP_PIPE_BARRIER', 'OP_KERNEL_END']


def test_put_nbi_requires_engine(setup_context):
    """put_nbi 未提供引擎时应直接报错。"""

    src = nl.malloc(1024)
    dst = nl.malloc(1024)

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.put_nbi(dst_buf, src_buf, 128, pe=1)

    with pytest.raises(TypeError):
        nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)


def test_put_nbi_rejects_unknown_engine(setup_context):
    """put_nbi 对非法引擎值抛出 ValueError。"""

    src = nl.malloc(1024)
    dst = nl.malloc(1024)

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.put_nbi(dst_buf, src_buf, 128, pe=1, engine='FOO')

    with pytest.raises(ValueError, match='Unsupported RMA engine'):
        nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)
