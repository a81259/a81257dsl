"""屏障操作单元测试 - TDD RED 阶段"""

import pytest
import netidsl as nl


@pytest.fixture
def setup_context():
    """初始化测试环境"""
    nl.init(rank=0, nranks=2)
    nl._host_context.hw_config.multi_rank_simulation = False
    yield
    nl._host_context.kernels = []


class TestBarrierCore:
    """barrier_core 测试"""

    def test_barrier_core_basic(self, setup_context):
        """测试基础屏障同步"""
        @nl.kernel
        def test_kernel():
            nl.barrier_core()

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        # 验证操作被记录
        assert any(op.op_type == 'OP_BARRIER_CORE' for op in ops)

    def test_barrier_all_basic(self, setup_context):
        """测试全屏障同步"""
        @nl.kernel
        def test_kernel():
            nl.barrier_all()

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        # 验证操作被记录（barrier_all 包含 barrier_core 和 barrier）
        op_types = [op.op_type for op in ops]
        assert 'OP_BARRIER_CORE' in op_types
        assert 'OP_BARRIER' in op_types

    def test_barrier_core_ordering(self, setup_context):
        """测试屏障操作顺序"""
        @nl.kernel
        def test_kernel():
            nl.signal_set(0x1000, 1, pe=0)
            nl.barrier_core()
            nl.signal_add(0x1000, 1, pe=0)

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        # 验证顺序：signal_set → barrier_core → signal_add
        set_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_SIGNAL_SET')
        barrier_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_BARRIER_CORE')
        add_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_SIGNAL_ADD')

        assert set_idx < barrier_idx < add_idx


class TestBarrierIntegration:
    """屏障操作集成测试"""

    def test_barrier_in_allgather_pattern(self, setup_context):
        """测试 allgather 模式中的屏障"""
        @nl.kernel
        def test_kernel():
            # 模拟 allgather 的屏障模式
            nl.signal_set(0x1000, 0, pe=0)
            nl.barrier_core()
            nl.signal_wait_until(0x1000, 'EQ', 0)
            nl.barrier_core()

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        barrier_ops = [op for op in ops if op.op_type == 'OP_BARRIER_CORE']
        assert len(barrier_ops) == 2  # 两个屏障操作
