"""同步事件契约测试。"""

import netidsl as nl
import pytest
from netidsl.hardware.events import HardwareEvents


def test_sync_ops_emit_required_fields():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        nl.cross_core_set_flag(channel=0x2, value=3, pipe="MTE3")
        nl.cross_core_wait_flag(channel=0x2, value=3)
        nl.pipe_barrier()
        nl.sync_all()
        HardwareEvents.set_flag(0, "MTE2_MTE3")
        HardwareEvents.wait_flag(0, "MTE2_MTE3")

    ops = nl.launch_kernel(k, args=(), aiv_num=2)

    set_flag = next(op for op in ops if op.op_type == "OP_SET_FLAG")
    wait_flag = next(op for op in ops if op.op_type == "OP_WAIT_FLAG")
    cc_set = next(op for op in ops if op.op_type == "OP_ASCENDC_CROSS_CORE_SET_FLAG")
    cc_wait = next(op for op in ops if op.op_type == "OP_ASCENDC_CROSS_CORE_WAIT_FLAG")
    pipe_barrier = next(op for op in ops if op.op_type == "OP_PIPE_BARRIER")
    syncall = next(op for op in ops if op.op_type == "OP_ASCENDC_SYNCALL")

    assert set_flag.params.get("event_type") == "MTE2_MTE3"
    assert set_flag.params.get("event_id") == 0
    assert wait_flag.params.get("event_type") == "MTE2_MTE3"
    assert wait_flag.params.get("event_id") == 0

    assert cc_set.params.get("channel") == 0x2
    assert cc_set.params.get("value") == 3
    assert cc_set.params.get("pipe") == "MTE3"
    assert cc_wait.params.get("channel") == 0x2
    assert cc_wait.params.get("value") == 3

    assert pipe_barrier.params.get("pipe") is not None
    assert syncall.params.get("is_aiv_only") is True
    assert syncall.params.get("sync_group") is not None


def test_signal_wait_check_emits_owner_and_compare_keys():
    nl.init(rank=0, nranks=4)
    nl.config_hardware(multi_rank_simulation=True, wait_assume_strict=True)
    sig = nl.malloc(8)

    @nl.kernel
    def k(sig_addr):
        nl.signal_wait_until(
            sig_addr=sig_addr,
            cmp="EQ",
            cmp_val=7,
            assume_satisfied=True,
            assume_value=7,
            assume_spins=1,
            assume_source="unit-test",
        )

    ops = nl.launch_kernel(k, args=(sig.addr,), aiv_num=1)
    check = next(op for op in ops if op.op_type == "OP_SIGNAL_WAIT_CHECK")

    assert check.params.get("sig_owner_pe") is not None
    assert check.params.get("cmp") == "EQ"
    assert check.params.get("cmp_val") == 7
    assert check.params.get("assume_satisfied") is True
    assert check.params.get("wait_kind") == "wait"
    # 语义推荐 sig_offset, 历史场景允许退化为 sig_addr.
    assert (
        check.params.get("sig_offset") is not None
        or check.params.get("sig_addr") is not None
    )


def test_gm_store_records_sig_offset_for_signal_key_alignment():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)
    sig = nl.malloc(16)

    @nl.kernel
    def k(sig_addr):
        nl.gm_store(sig_addr, 1, pe=0)

    ops = nl.launch_kernel(k, args=(sig.addr,), aiv_num=1)
    store = next(op for op in ops if op.op_type == "OP_GM_STORE" and op.level == "hardware")
    assert store.params.get("sig_owner_pe") == 0
    assert store.params.get("sig_offset") is not None


def test_pipe_barrier_rejects_pipe_s():
    nl.init(rank=0, nranks=1)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        nl.pipe_barrier("PIPE_S")

    with pytest.raises(ValueError, match="PIPE_S"):
        nl.launch_kernel(k, args=(), aiv_num=1)
