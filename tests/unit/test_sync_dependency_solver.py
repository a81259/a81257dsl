"""同步依赖求解器行为测试。"""

from netidsl.core.operation import Operation
from netidsl.simulator.op_mapper import infer_dependencies, map_operation


def _make_copy(op_type: str, seq: int, *, op_id: str) -> dict:
    op = Operation(op_type, level="hardware", kernel_id="r0_k0_v0", op_id=op_id)
    op.rank = 0
    op.aiv_idx = 0
    op.params = {"size": 128}
    return map_operation(op, seq=seq)


def test_no_direct_cross_resource_dependency_without_sync_event():
    gm2ub = _make_copy("OP_COPY_GM2UB", seq=0, op_id="hw_copy_in")
    ub2gm = _make_copy("OP_COPY_UB2GM", seq=1, op_id="hw_copy_out")

    mapped = [gm2ub, ub2gm]
    infer_dependencies(mapped)

    # 没有显式同步事件时, 不应自动生成跨资源依赖.
    assert mapped[0]["engine"] == "MTE2"
    assert mapped[1]["engine"] == "MTE3"
    assert mapped[0]["event_id"] not in mapped[1]["deps"]


def test_dependency_is_expressed_via_set_wait_chain():
    prod = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0", op_id="prod")
    prod.rank = 0
    prod.aiv_idx = 0
    prod.params = {"size": 128}

    set_flag = Operation("OP_SET_FLAG", level="hardware", kernel_id="r0_k0_v0", op_id="set0")
    set_flag.rank = 0
    set_flag.aiv_idx = 0
    set_flag.params = {"event_id": 0, "event_type": "MTE2_MTE3", "deps": ["prod"]}

    wait_flag = Operation("OP_WAIT_FLAG", level="hardware", kernel_id="r0_k0_v0", op_id="wait0")
    wait_flag.rank = 0
    wait_flag.aiv_idx = 0
    wait_flag.params = {"event_id": 0, "event_type": "MTE2_MTE3"}

    cons = Operation("OP_COPY_UB2GM", level="hardware", kernel_id="r0_k0_v0", op_id="cons")
    cons.rank = 0
    cons.aiv_idx = 0
    cons.params = {"size": 128, "deps": ["wait0"]}

    mapped = [
        map_operation(prod, seq=0),
        map_operation(set_flag, seq=1),
        map_operation(wait_flag, seq=2),
        map_operation(cons, seq=3),
    ]
    infer_dependencies(mapped)

    event_id_by_op = {ev["op_id"]: ev["event_id"] for ev in mapped}
    assert event_id_by_op["prod"] in mapped[1]["deps"]
    assert event_id_by_op["set0"] in mapped[2]["deps"]
    assert event_id_by_op["wait0"] in mapped[3]["deps"]


def test_wait_flag_not_control_gate_dependency_for_following_mte_target_op():
    prod = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0", op_id="prod")
    prod.rank = 0
    prod.aiv_idx = 0
    prod.params = {"size": 128}

    set_flag = Operation("OP_SET_FLAG", level="hardware", kernel_id="r0_k0_v0", op_id="set0")
    set_flag.rank = 0
    set_flag.aiv_idx = 0
    set_flag.params = {"event_id": 0, "event_type": "MTE2_MTE3", "deps": ["prod"]}

    wait_flag = Operation("OP_WAIT_FLAG", level="hardware", kernel_id="r0_k0_v0", op_id="wait0")
    wait_flag.rank = 0
    wait_flag.aiv_idx = 0
    wait_flag.params = {"event_id": 0, "event_type": "MTE2_MTE3"}

    ub2gm = Operation("OP_COPY_UB2GM", level="hardware", kernel_id="r0_k0_v0", op_id="copy_out")
    ub2gm.rank = 0
    ub2gm.aiv_idx = 0
    ub2gm.params = {"size": 128}

    mapped = [
        map_operation(prod, seq=0),
        map_operation(set_flag, seq=1),
        map_operation(wait_flag, seq=2),
        map_operation(ub2gm, seq=3),
    ]
    infer_dependencies(mapped)

    # WaitFlag 不作为跨 lane 全局 gate，但同 lane 仍需保持程序顺序。
    # 因此 copy_out 通过 lane 顺序依赖 wait0，而不是额外依赖 set0。
    assert mapped[2]["event_id"] in mapped[3]["deps"]
    assert mapped[1]["event_id"] not in mapped[3]["deps"]


def test_control_gate_applies_once_per_lane_and_reapplies_after_new_gate():
    gate0 = Operation("OP_PIPE_BARRIER", level="hardware", kernel_id="r0_k0_v0", op_id="gate0")
    gate0.rank = 0
    gate0.aiv_idx = 0
    gate0.params = {"pipe": "PIPE_ALL"}

    mte2_0 = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0", op_id="mte2_0")
    mte2_0.rank = 0
    mte2_0.aiv_idx = 0
    mte2_0.params = {"size": 64}

    mte2_1 = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0", op_id="mte2_1")
    mte2_1.rank = 0
    mte2_1.aiv_idx = 0
    mte2_1.params = {"size": 64}

    gate1 = Operation("OP_PIPE_BARRIER", level="hardware", kernel_id="r0_k0_v0", op_id="gate1")
    gate1.rank = 0
    gate1.aiv_idx = 0
    gate1.params = {"pipe": "PIPE_ALL"}

    mte2_2 = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0", op_id="mte2_2")
    mte2_2.rank = 0
    mte2_2.aiv_idx = 0
    mte2_2.params = {"size": 64}

    mapped = [
        map_operation(gate0, seq=0),
        map_operation(mte2_0, seq=1),
        map_operation(mte2_1, seq=2),
        map_operation(gate1, seq=3),
        map_operation(mte2_2, seq=4),
    ]
    infer_dependencies(mapped)

    gate0_eid = mapped[0]["event_id"]
    gate1_eid = mapped[3]["event_id"]
    assert gate0_eid in mapped[1]["deps"]
    assert gate0_eid not in mapped[2]["deps"]
    assert gate1_eid in mapped[4]["deps"]
