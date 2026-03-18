"""信号操作单元测试 - TDD RED 阶段"""

import pytest
import netidsl as nl


@pytest.fixture
def setup_context():
    """初始化测试环境"""
    nl.init(rank=0, nranks=2)
    nl._host_context.hw_config.multi_rank_simulation = False
    yield
    nl._host_context.kernels = []


class TestSignalSet:
    """signal_set 测试"""

    def test_signal_set_local(self, setup_context):
        """测试本地信号设置"""
        sig_addr = 0x1000
        sig_value = 42
        expected_local_addr = (0x10 << 40) + sig_addr

        @nl.kernel
        def test_kernel():
            nl.signal_set(sig_addr, sig_value, pe=0)

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        # 验证操作被记录
        assert any(op.op_type == 'OP_SIGNAL_SET' for op in ops)
        signal_op = next(op for op in ops if op.op_type == 'OP_SIGNAL_SET')
        assert signal_op.params['sig_addr'] == expected_local_addr
        assert signal_op.params['sig_owner_pe'] == 0
        assert signal_op.params['sig_value'] == sig_value
        assert signal_op.params['pe'] == 0
        hw_children = [op for op in ops if op.level == 'hardware' and op.parent_op_id == signal_op.op_id]
        assert any(op.op_type == 'OP_GM_STORE' for op in hw_children)
        store = next(op for op in hw_children if op.op_type == 'OP_GM_STORE')
        assert store.params['sig_addr'] == expected_local_addr
        assert store.params['sig_owner_pe'] == 0

    def test_signal_set_remote(self, setup_context):
        """测试远端信号设置"""
        sig_addr = 0x2000
        sig_value = 100
        expected_remote_addr = (0x11 << 40) + sig_addr

        @nl.kernel
        def test_kernel():
            nl.signal_set(sig_addr, sig_value, pe=1)

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        signal_op = next(op for op in ops if op.op_type == 'OP_SIGNAL_SET')
        assert signal_op.params['pe'] == 1
        assert signal_op.params['sig_owner_pe'] == 1
        assert signal_op.params['sig_addr'] == expected_remote_addr
        hw_children = [op for op in ops if op.level == 'hardware' and op.parent_op_id == signal_op.op_id]
        store = next(op for op in hw_children if op.op_type == 'OP_GM_STORE')
        assert store.params['sig_owner_pe'] == 1
        assert store.params['sig_addr'] == expected_remote_addr


class TestSignalAdd:
    """signal_add 测试"""

    def test_signal_add_local(self, setup_context):
        """测试本地信号原子加"""
        sig_addr = 0x1000
        sig_value = 10

        @nl.kernel
        def test_kernel():
            nl.signal_add(sig_addr, sig_value, pe=0)

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        assert any(op.op_type == 'OP_SIGNAL_ADD' for op in ops)
        signal_op = next(op for op in ops if op.op_type == 'OP_SIGNAL_ADD')
        assert signal_op.params['sig_value'] == sig_value

    def test_signal_add_remote(self, setup_context):
        """测试远端信号原子加"""
        @nl.kernel
        def test_kernel():
            nl.signal_add(0x2000, 5, pe=1)

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        signal_op = next(op for op in ops if op.op_type == 'OP_SIGNAL_ADD')
        assert signal_op.params['pe'] == 1


class TestSignalWaitUntil:
    """signal_wait_until 测试"""

    def test_signal_wait_until_eq(self, setup_context):
        """测试等待信号等于某值"""
        sig_addr = 0x1000
        cmp_val = 42

        @nl.kernel
        def test_kernel():
            nl.signal_wait_until(sig_addr, 'EQ', cmp_val)

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        assert any(op.op_type == 'OP_SIGNAL_WAIT_UNTIL' for op in ops)
        wait_op = next(op for op in ops if op.op_type == 'OP_SIGNAL_WAIT_UNTIL')
        assert wait_op.params['cmp'] == 'EQ'
        assert wait_op.params['cmp_val'] == cmp_val
        hw_children = [op for op in ops if op.level == 'hardware' and op.parent_op_id == wait_op.op_id]
        assert any(op.op_type == 'OP_SIGNAL_WAIT_CHECK' for op in hw_children)

    def test_signal_wait_until_ge(self, setup_context):
        """测试等待信号大于等于某值"""
        sig_addr = 0x1000
        cmp_val = 10

        @nl.kernel
        def test_kernel():
            nl.signal_wait_until(sig_addr, 'GE', cmp_val)

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        wait_op = next(op for op in ops if op.op_type == 'OP_SIGNAL_WAIT_UNTIL')
        assert wait_op.params['cmp'] == 'GE'

    def test_signal_wait_until_assume_path_still_validates_cmp(self, setup_context):
        """assume 路径也必须校验比较符合法性。"""
        sig_addr = 0x1000

        @nl.kernel
        def test_kernel():
            nl.signal_wait_until(
                sig_addr,
                'BAD',
                1,
                assume_satisfied=True,
                assume_value=1,
                assume_spins=1,
            )

        with pytest.raises(ValueError, match="Unsupported comparator"):
            nl.launch_kernel(test_kernel, args=(), aiv_num=1)


class TestSignalFetch:
    """signal_fetch 测试"""

    def test_signal_fetch_local(self, setup_context):
        """测试读取本地信号"""
        sig_addr = 0x1000

        @nl.kernel
        def test_kernel():
            val = nl.signal_fetch(sig_addr, pe=0)

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        assert any(op.op_type == 'OP_SIGNAL_FETCH' for op in ops)


class TestSignalIntegration:
    """信号操作集成测试"""

    def test_signal_workflow(self, setup_context):
        """测试完整的信号工作流"""
        sig_addr = 0x1000

        @nl.kernel
        def test_kernel():
            # 设置初始值
            nl.signal_set(sig_addr, 0, pe=0)
            # 原子加
            nl.signal_add(sig_addr, 1, pe=0)
            # 等待
            nl.signal_wait_until(sig_addr, 'EQ', 1)

        nl.launch_kernel(test_kernel, args=(), aiv_num=1)
        ops = nl._host_context.kernels[0]

        op_types = [op.op_type for op in ops]
        assert 'OP_SIGNAL_SET' in op_types
        assert 'OP_SIGNAL_ADD' in op_types
        assert 'OP_SIGNAL_WAIT_UNTIL' in op_types

        # 验证顺序
        set_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_SIGNAL_SET')
        add_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_SIGNAL_ADD')
        wait_idx = next(i for i, op in enumerate(ops) if op.op_type == 'OP_SIGNAL_WAIT_UNTIL')

        assert set_idx < add_idx < wait_idx


def test_signal_wait_until_peer_ptr_addr_records_owner_and_actual_addr():
    """peer_ptr 结果传入 wait 时，应记录 owner 与真实访问地址。"""
    p2p_bases = {0: 0x100000, 1: 0x200000}
    nl.init(rank=0, nranks=2, heap_base=0x5000, p2p_heap_bases=p2p_bases)
    nl.config_hardware(multi_rank_simulation=False)
    flag = nl.malloc(8)

    peer_addr = nl.peer_ptr(flag.addr, pe=1)

    @nl.kernel
    def k(addr):
        nl.signal_wait_until(addr, 'EQ', 1, max_spins=1)

    ops = nl.launch_kernel(k, args=(peer_addr,), aiv_num=1)
    wait_op = next(op for op in ops if op.op_type == 'OP_SIGNAL_WAIT_UNTIL')
    wait_check = next(
        op for op in ops
        if op.op_type == 'OP_SIGNAL_WAIT_CHECK' and op.parent_op_id == wait_op.op_id
    )
    assert wait_check.params['sig_owner_pe'] == 1
    assert wait_check.params['sig_addr'] == peer_addr
    assert wait_check.params['spins'] == 1


def test_signal_wait_until_peer_ptr_rank0_addr_keeps_owner_zero():
    """peer_ptr(..., pe=0) 结果传入 wait 时，owner 必须保持 0。"""
    p2p_bases = {0: 0x100000, 1: 0x200000}
    nl.init(rank=1, nranks=2, heap_base=0x5000, p2p_heap_bases=p2p_bases)
    nl.config_hardware(multi_rank_simulation=False)
    flag = nl.malloc(8)

    peer_addr = nl.peer_ptr(flag.addr, pe=0)

    @nl.kernel
    def k(addr):
        nl.signal_wait_until(addr, 'EQ', 1, max_spins=1)

    ops = nl.launch_kernel(k, args=(peer_addr,), aiv_num=1)
    wait_op = next(op for op in ops if op.op_type == 'OP_SIGNAL_WAIT_UNTIL')
    wait_check = next(
        op for op in ops
        if op.op_type == 'OP_SIGNAL_WAIT_CHECK' and op.parent_op_id == wait_op.op_id
    )
    assert wait_op.params['sig_owner_pe'] == 0
    assert wait_check.params['sig_owner_pe'] == 0
    assert wait_check.params['sig_addr'] == peer_addr
