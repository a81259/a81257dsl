"""地址语义一致性测试: 地址字段应记录为全局地址。"""

import pytest

import netidsl as nl


RANK_BASE_SHIFT = 40
RANK_OFFSET_MASK = (1 << RANK_BASE_SHIFT) - 1


@pytest.fixture(autouse=True)
def _cleanup_context():
    yield
    nl.finalize()


def _rank_base(rank: int) -> int:
    return (0x10 + rank) << RANK_BASE_SHIFT


def _expected_global_addr(raw_addr: int, target_rank: int) -> int:
    offset = int(raw_addr) & RANK_OFFSET_MASK
    return _rank_base(target_rank) + offset


def _create_runtime(rank: int, nranks: int = 2) -> nl.RankRuntime:
    p2p_heap_bases = {pe: _rank_base(pe) for pe in range(nranks)}
    return nl.create_runtime(rank=rank, nranks=nranks, p2p_heap_bases=p2p_heap_bases)


def test_runtime_memory_scalar_records_global_addr_for_current_rank():
    rt = _create_runtime(rank=1, nranks=2)
    try:
        buf = rt.malloc(64)

        @nl.kernel
        def k():
            nl.gm_store(buf.addr, 1)
            nl.gm_load(buf.addr)
            nl.cache_line_invalidate(buf.addr)

        ops = rt.launch_kernel(k, args=(), aiv_num=1)
        expected = _expected_global_addr(buf.addr, target_rank=1)

        store_op = next(
            op for op in ops
            if op.rank == 1 and op.level == "primitive" and op.op_type == "OP_GM_STORE"
        )
        load_op = next(
            op for op in ops
            if op.rank == 1 and op.level == "primitive" and op.op_type == "OP_GM_LOAD"
        )
        invalidate_op = next(
            op for op in ops
            if op.rank == 1 and op.level == "hardware" and op.op_type == "OP_CACHE_LINE_INVALIDATE"
        )

        assert store_op.params["addr"] == expected
        assert store_op.params["resolved_addr"] == expected
        assert load_op.params["addr"] == expected
        assert load_op.params["resolved_addr"] == expected
        assert invalidate_op.params["addr"] == expected
        assert invalidate_op.params["resolved_addr"] == expected
    finally:
        rt.finalize()


def test_runtime_wait_test_records_global_addr_for_current_rank():
    rt = _create_runtime(rank=1, nranks=2)
    try:
        buf = rt.malloc(64)

        @nl.kernel
        def k():
            nl.gm_store(buf.addr, 1)
            nl.wait_until(buf.addr, "EQ", 1)
            nl.test(buf.addr, "EQ", 1)

        ops = rt.launch_kernel(k, args=(), aiv_num=1)
        expected = _expected_global_addr(buf.addr, target_rank=1)

        wait_op = next(
            op for op in ops
            if op.rank == 1 and op.level == "primitive" and op.op_type == "OP_WAIT_UNTIL"
        )
        test_op = next(
            op for op in ops
            if op.rank == 1 and op.level == "primitive" and op.op_type == "OP_TEST"
        )
        assert wait_op.params["addr"] == expected
        assert test_op.params["addr"] == expected

        poll_hw = [
            op for op in ops
            if op.rank == 1
            and op.op_type in {"OP_GM_LOAD", "OP_CACHE_LINE_INVALIDATE"}
            and op.parent_op_id in {wait_op.op_id, test_op.op_id}
        ]
        assert poll_hw, "wait/test 应记录至少一次硬件轮询操作"
        for op in poll_hw:
            assert op.params["addr"] == expected
            assert op.params["resolved_addr"] == expected
    finally:
        rt.finalize()


def test_runtime_signal_wait_uses_current_rank_as_owner_for_local_addr():
    rt = _create_runtime(rank=1, nranks=2)
    try:
        flag = rt.malloc(8)

        @nl.kernel
        def k(addr):
            nl.signal_wait_until(addr, "EQ", 0, max_spins=1)

        ops = rt.launch_kernel(k, args=(flag.addr,), aiv_num=1)
        expected = _expected_global_addr(flag.addr, target_rank=1)

        wait_op = next(
            op for op in ops
            if op.rank == 1 and op.level == "primitive" and op.op_type == "OP_SIGNAL_WAIT_UNTIL"
        )
        wait_check = next(
            op for op in ops
            if op.rank == 1 and op.level == "hardware"
            and op.op_type == "OP_SIGNAL_WAIT_CHECK"
            and op.parent_op_id == wait_op.op_id
        )
        assert wait_op.params["sig_owner_pe"] == 1
        assert wait_op.params["sig_addr"] == expected
        assert wait_check.params["sig_owner_pe"] == 1
        assert wait_check.params["sig_addr"] == expected
    finally:
        rt.finalize()


def test_peer_ptr_is_idempotent_for_already_global_addr():
    nl.init(rank=0, nranks=2, p2p_heap_bases={0: _rank_base(0), 1: _rank_base(1)})
    buf = nl.malloc(32)
    peer_addr = nl.peer_ptr(buf.addr, pe=1)

    assert peer_addr == _expected_global_addr(buf.addr, target_rank=1)
    assert nl.peer_ptr(peer_addr, pe=1) == peer_addr
