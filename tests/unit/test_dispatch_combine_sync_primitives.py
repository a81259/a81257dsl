"""dispatch+combine cross-rank sync helper 测试。"""

import pytest

import netidsl as nl


@pytest.fixture
def setup_context():
    nl.init(rank=0, nranks=4)
    nl.config_hardware(multi_rank_simulation=False, wait_assume_strict=True)
    yield
    nl._host_context.kernels = []


def test_cross_rank_sync_records_peer_metadata_for_two_ranks(setup_context):
    sync_base = nl.malloc(4096)

    @nl.kernel
    def k():
        nl.cross_rank_sync(sync_base.addr, rank_size=2, rank=0, count=3, assume_mode=True, accept_next=True)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)

    sync_ops = [op for op in ops if op.op_type == "OP_CROSS_RANK_SYNC"]
    assert len(sync_ops) == 2
    assert {op.params["peer"] for op in sync_ops} == {0, 1}
    assert all(op.params["phase"] == "cross_rank_sync" for op in sync_ops)
    assert all(op.params["accept_next"] is True for op in sync_ops)

    wait_ops = [op for op in ops if op.op_type == "OP_SIGNAL_WAIT_UNTIL"]
    assert wait_ops, "expected signal waits emitted by cross_rank_sync"
    assert all(op.params["cmp"] == "GE" for op in wait_ops)
    assert all(op.params["cmp_val"] == 3 for op in wait_ops)


def test_cross_rank_sync_records_all_peers_for_four_ranks(setup_context):
    sync_base = nl.malloc(4096)

    @nl.kernel
    def k():
        nl.cross_rank_sync(sync_base.addr, rank_size=4, rank=1, count=7, assume_mode=True, accept_next=False)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    sync_ops = [op for op in ops if op.op_type == "OP_CROSS_RANK_SYNC"]

    assert len(sync_ops) == 4
    assert {op.params["peer"] for op in sync_ops} == {0, 1, 2, 3}
    assert all(op.params["count"] == 7 for op in sync_ops)
    assert all(op.params["rank_size"] == 4 for op in sync_ops)
    assert all(op.params["accept_next"] is False for op in sync_ops)

    assert len([op for op in ops if op.op_type == "OP_GM_STORE"]) >= 4
    assert len([op for op in ops if op.op_type == "OP_CACHE_LINE_INVALIDATE"]) >= 4


def test_cross_rank_sync_partitions_peers_across_aivs(setup_context):
    sync_base = nl.malloc(4096)

    @nl.kernel
    def k():
        nl.cross_rank_sync(sync_base.addr, rank_size=4, rank=0, count=5, assume_mode=True, accept_next=True)

    ops = nl.launch_kernel(k, args=(), aiv_num=2)
    sync_ops = [op for op in ops if op.op_type == "OP_CROSS_RANK_SYNC"]

    # 两个 AIV 按 vec_id/vec_size 分担 peer，聚合后仍覆盖全部 peer。
    assert {op.params["peer"] for op in sync_ops} == {0, 1, 2, 3}
    # 每个 AIV 各写一次本地 sync_base 计数。
    sync_base_updates = [
        op for op in ops
        if op.op_type == "OP_GM_STORE"
        and op.level == "hardware"
        and op.params.get("pe") == 0
        and op.params.get("value") == 5
    ]
    assert len(sync_base_updates) >= 2
