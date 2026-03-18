from netidsl.core.operation import Operation
from netidsl.simulator.op_mapper import infer_dependencies, map_operation


def test_map_copy_op_to_mte_lane():
    op = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v3")
    op.rank = 0
    op.aiv_idx = 3
    op.params = {"size": 1024, "pe": 1}

    mapped = map_operation(op, seq=0)
    assert mapped["lane_id"] == "r0.aiv3.mte2"
    assert mapped["engine"] == "MTE2"
    assert mapped["size"] == 1024


def test_map_gm2l1_op_to_mte2_lane():
    op = Operation("OP_COPY_GM2L1", level="hardware", kernel_id="r0_k0_v1")
    op.rank = 0
    op.aiv_idx = 1
    op.params = {"size": 2048}

    mapped = map_operation(op, seq=0)
    assert mapped["lane_id"] == "r0.aiv1.mte2"
    assert mapped["engine"] == "MTE2"
    assert mapped["size"] == 2048


def test_map_fixpipe_op_to_pipe_fix_lane():
    op = Operation("OP_FIXPIPE_L0C2GM", level="hardware", kernel_id="r0_k0_v2")
    op.rank = 0
    op.aiv_idx = 2
    op.params = {"size": 4096}

    mapped = map_operation(op, seq=0)
    assert mapped["lane_id"] == "r0.aiv2.pipe_fix"
    assert mapped["engine"] == "PIPE_FIX"
    assert mapped["size"] == 4096


def test_wait_flag_depends_on_set_flag():
    set_op = Operation("OP_SET_FLAG", level="hardware", kernel_id="r0_k0_v0")
    set_op.rank = 0
    set_op.aiv_idx = 0
    set_op.params = {"event_id": 3, "event_type": "MTE2_MTE3"}

    wait_op = Operation("OP_WAIT_FLAG", level="hardware", kernel_id="r0_k0_v0")
    wait_op.rank = 0
    wait_op.aiv_idx = 0
    wait_op.params = {"event_id": 3, "event_type": "MTE2_MTE3"}

    mapped = [map_operation(set_op, seq=0), map_operation(wait_op, seq=1)]
    infer_dependencies(mapped)
    assert mapped[1]["deps"]
    assert mapped[0]["event_id"] in mapped[1]["deps"]


def test_map_operation_keeps_parent_primitive_type_and_remote_pe():
    op = Operation(
        "OP_GM_STORE",
        level="hardware",
        kernel_id="r0_k0_v0",
        op_id="k0_hw_store",
        parent_op_id="k0_pr_signal_set",
    )
    op.rank = 0
    op.aiv_idx = 0
    op.params = {"pe": 3, "sig_owner_pe": 3, "sig_addr": 0x9000, "value": 1}

    mapped = map_operation(
        op,
        seq=0,
        op_type_by_id={"k0_pr_signal_set": "OP_SIGNAL_SET"},
    )
    assert mapped["primitive_op_type"] == "OP_SIGNAL_SET"
    assert mapped["parent_op_type"] == "OP_SIGNAL_SET"
    assert mapped["remote_pe"] == 3


def test_syncall_waits_for_all_participant_aiv_arrivals():
    op0 = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0")
    op0.rank = 0
    op0.aiv_idx = 0
    op0.params = {"size": 1024}
    op1 = Operation("OP_ASCENDC_SYNCALL", level="hardware", kernel_id="r0_k0_v0")
    op1.rank = 0
    op1.aiv_idx = 0
    op1.params = {"is_aiv_only": True}

    op2 = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k1_v1")
    op2.rank = 0
    op2.aiv_idx = 1
    op2.params = {"size": 2048}
    op3 = Operation("OP_ASCENDC_SYNCALL", level="hardware", kernel_id="r0_k1_v1")
    op3.rank = 0
    op3.aiv_idx = 1
    op3.params = {"is_aiv_only": True}

    mapped = [
        map_operation(op0, seq=0),
        map_operation(op1, seq=1),
        map_operation(op2, seq=2),
        map_operation(op3, seq=3),
    ]
    infer_dependencies(mapped)

    sync0 = mapped[1]
    sync1 = mapped[3]
    assert mapped[0]["event_id"] in sync0["deps"]
    assert mapped[2]["event_id"] in sync0["deps"]
    assert mapped[0]["event_id"] in sync1["deps"]
    assert mapped[2]["event_id"] in sync1["deps"]


def test_signal_wait_check_runtime_depends_on_store_with_same_signal_key():
    store_op = Operation("OP_GM_STORE", level="hardware", kernel_id="r0_k0_v0")
    store_op.rank = 0
    store_op.aiv_idx = 0
    store_op.params = {"sig_owner_pe": 3, "sig_addr": 0x9000, "value": 1}

    wait_op = Operation("OP_SIGNAL_WAIT_CHECK", level="hardware", kernel_id="r0_k1_v1")
    wait_op.rank = 0
    wait_op.aiv_idx = 1
    wait_op.params = {"sig_owner_pe": 3, "sig_addr": 0x9000, "cmp": "GE", "cmp_val": 1}

    mapped = [map_operation(store_op, seq=0), map_operation(wait_op, seq=1)]
    infer_dependencies(mapped)

    assert mapped[0]["event_id"] in mapped[1]["runtime_deps"]
    assert mapped[0]["event_id"] not in mapped[1]["deps"]


def test_rdma_poll_cq_uses_runtime_deps_to_posts():
    post = Operation("OP_RDMA_POST_SEND", level="hardware", kernel_id="r0_k0_v0")
    post.rank = 0
    post.aiv_idx = 0
    post.params = {"qp_idx": 1}

    poll = Operation("OP_RDMA_POLL_CQ", level="hardware", kernel_id="r0_k0_v1")
    poll.rank = 0
    poll.aiv_idx = 1
    poll.params = {"qp_idx": 1}

    mapped = [map_operation(post, seq=0), map_operation(poll, seq=1)]
    infer_dependencies(mapped)

    assert mapped[0]["event_id"] in mapped[1]["runtime_deps"]
    assert mapped[0]["event_id"] not in mapped[1]["deps"]


def test_placeholder_event_inherits_parent_primitive_params():
    primitive = Operation(
        "OP_COMPUTE_STAGE",
        level="primitive",
        kernel_id="r0_k0_v0",
        op_id="k0_pr_compute",
        unit="AIC",
        stage_id="gmm1",
        resource_claims=[{"resource": "MTE1", "bytes": 128}],
    )
    primitive.rank = 0
    primitive.aiv_idx = 0

    placeholder = Operation(
        "OP_COMPUTE_STAGE_PH",
        level="hardware",
        kernel_id="r0_k0_v0",
        op_id="k0_hw_compute_ph",
        parent_op_id="k0_pr_compute",
        decomposition_mode="placeholder",
    )
    placeholder.rank = 0
    placeholder.aiv_idx = 0

    mapped = map_operation(
        placeholder,
        seq=5,
        op_type_by_id={"k0_pr_compute": "OP_COMPUTE_STAGE"},
        op_by_id={"k0_pr_compute": primitive},
    )

    assert mapped["primitive_op_type"] == "OP_COMPUTE_STAGE"
    assert mapped["engine"] == "AIC"
    assert mapped["lane_id"] == "r0.aiv0.aic"
    assert mapped["params"]["primitive_params"]["unit"] == "AIC"
    assert mapped["params"]["stage_id"] == "gmm1"
    assert mapped["params"]["resource_claims"][0]["resource"] == "MTE1"
    assert mapped["size"] == 128


def test_segmented_copy_placeholder_uses_mte_direction_engine():
    primitive = Operation(
        "OP_SEGMENTED_PEER_COPY",
        level="primitive",
        kernel_id="r0_k0_v0",
        op_id="k0_pr_seg",
        engine="MTE",
        direction="put",
        actual_bytes=4096,
    )
    primitive.rank = 0
    primitive.aiv_idx = 2

    placeholder = Operation(
        "OP_SEGMENTED_PEER_COPY_PH",
        level="hardware",
        kernel_id="r0_k0_v2",
        op_id="k0_hw_seg_ph",
        parent_op_id="k0_pr_seg",
    )
    placeholder.rank = 0
    placeholder.aiv_idx = 2

    mapped = map_operation(
        placeholder,
        seq=6,
        op_type_by_id={"k0_pr_seg": "OP_SEGMENTED_PEER_COPY"},
        op_by_id={"k0_pr_seg": primitive},
    )
    assert mapped["engine"] == "MTE3"
    assert mapped["lane_id"] == "r0.aiv2.mte3"
    assert mapped["size"] == 4096


def test_placeholder_falls_back_to_parent_primitive_engine_map():
    primitive = Operation(
        "OP_GM_STORE",
        level="primitive",
        kernel_id="r0_k0_v0",
        op_id="k0_pr_store",
        addr=0x1000,
        value=1,
    )
    primitive.rank = 0
    primitive.aiv_idx = 0

    placeholder = Operation(
        "OP_GM_STORE_PH",
        level="hardware",
        kernel_id="r0_k0_v0",
        op_id="k0_hw_store_ph",
        parent_op_id="k0_pr_store",
    )
    placeholder.rank = 0
    placeholder.aiv_idx = 0

    mapped = map_operation(
        placeholder,
        seq=7,
        op_type_by_id={"k0_pr_store": "OP_GM_STORE"},
        op_by_id={"k0_pr_store": primitive},
    )
    assert mapped["engine"] == "SCALAR"
    assert mapped["lane_id"] == "r0.aiv0.scalar"


def test_placeholder_decodes_repr_struct_params_from_pb():
    primitive = Operation(
        "OP_COMPUTE_STAGE",
        level="primitive",
        kernel_id="r0_k0_v0",
        op_id="k0_pr_compute_repr",
        unit="AIC",
        resource_claims="[{'resource': 'MTE1', 'bytes': 256}]",
        metrics="{'actual_bytes': 512, 'logical_bytes': 1024}",
    )
    primitive.rank = 0
    primitive.aiv_idx = 1

    placeholder = Operation(
        "OP_COMPUTE_STAGE_PH",
        level="hardware",
        kernel_id="r0_k0_v1",
        op_id="k0_hw_compute_repr_ph",
        parent_op_id="k0_pr_compute_repr",
    )
    placeholder.rank = 0
    placeholder.aiv_idx = 1

    mapped = map_operation(
        placeholder,
        seq=8,
        op_type_by_id={"k0_pr_compute_repr": "OP_COMPUTE_STAGE"},
        op_by_id={"k0_pr_compute_repr": primitive},
    )
    assert isinstance(mapped["params"]["resource_claims"], list)
    assert isinstance(mapped["params"]["metrics"], dict)
    assert mapped["size"] == 512


def test_explicit_dep_op_id_is_resolved_to_event_id():
    first = Operation(
        "OP_COPY_GM2UB",
        level="hardware",
        kernel_id="r0_k0_v0",
        op_id="k0_hw_claim_0",
        engine="MTE2",
        size=128,
    )
    first.rank = 0
    first.aiv_idx = 0

    second = Operation(
        "OP_COPY_UB2GM",
        level="hardware",
        kernel_id="r0_k0_v0",
        op_id="k0_hw_claim_1",
        engine="MTE3",
        size=128,
        deps=["k0_hw_claim_0"],
    )
    second.rank = 0
    second.aiv_idx = 0

    mapped = [map_operation(first, seq=0), map_operation(second, seq=1)]
    infer_dependencies(mapped)
    assert mapped[0]["event_id"] in mapped[1]["deps"]


def test_cross_engine_ops_do_not_gain_implicit_deps_without_sync():
    first = Operation(
        "OP_COMPUTE_STAGE_PH",
        level="hardware",
        kernel_id="r0_k0_v0",
        op_id="k0_hw_aic_0",
        engine="AIC",
        size=64,
    )
    first.rank = 0
    first.aiv_idx = 0

    second = Operation(
        "OP_COMPUTE_STAGE_PH",
        level="hardware",
        kernel_id="r0_k0_v0",
        op_id="k0_hw_aiv_0",
        engine="AIV",
        size=64,
    )
    second.rank = 0
    second.aiv_idx = 0

    mapped = [map_operation(first, seq=0), map_operation(second, seq=1)]
    infer_dependencies(mapped)
    assert mapped[1]["deps"] == []


def test_pipe_all_depends_on_all_previous_pipes_on_same_aiv():
    gm2ub = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0", op_id="copy_in")
    gm2ub.rank = 0
    gm2ub.aiv_idx = 0
    gm2ub.params = {"size": 128}

    ub2gm = Operation("OP_COPY_UB2GM", level="hardware", kernel_id="r0_k0_v0", op_id="copy_out")
    ub2gm.rank = 0
    ub2gm.aiv_idx = 0
    ub2gm.params = {"size": 128}

    barrier = Operation("OP_PIPE_BARRIER", level="hardware", kernel_id="r0_k0_v0", op_id="pipe_all")
    barrier.rank = 0
    barrier.aiv_idx = 0
    barrier.params = {"pipe": "PIPE_ALL"}

    mapped = [
        map_operation(gm2ub, seq=0),
        map_operation(ub2gm, seq=1),
        map_operation(barrier, seq=2),
    ]
    infer_dependencies(mapped)

    assert mapped[0]["event_id"] in mapped[2]["deps"]
    assert mapped[1]["event_id"] in mapped[2]["deps"]


def test_syncall_depends_on_all_previous_pipes_on_same_aiv():
    gm2ub = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0", op_id="copy_in")
    gm2ub.rank = 0
    gm2ub.aiv_idx = 0
    gm2ub.params = {"size": 128}

    ub2gm = Operation("OP_COPY_UB2GM", level="hardware", kernel_id="r0_k0_v0", op_id="copy_out")
    ub2gm.rank = 0
    ub2gm.aiv_idx = 0
    ub2gm.params = {"size": 128}

    syncall = Operation("OP_ASCENDC_SYNCALL", level="hardware", kernel_id="r0_k0_v0", op_id="sync_all")
    syncall.rank = 0
    syncall.aiv_idx = 0
    syncall.params = {"sync_group": "rank_all_aiv"}

    mapped = [
        map_operation(gm2ub, seq=0),
        map_operation(ub2gm, seq=1),
        map_operation(syncall, seq=2),
    ]
    infer_dependencies(mapped)

    assert mapped[0]["event_id"] in mapped[2]["deps"]
    assert mapped[1]["event_id"] in mapped[2]["deps"]


def test_control_gate_attaches_once_per_lane_after_pipe_barrier():
    barrier = Operation("OP_PIPE_BARRIER", level="hardware", kernel_id="r0_k0_v0", op_id="pipe_all")
    barrier.rank = 0
    barrier.aiv_idx = 0
    barrier.params = {"pipe": "PIPE_ALL"}

    mte2_0 = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0", op_id="mte2_0")
    mte2_0.rank = 0
    mte2_0.aiv_idx = 0
    mte2_0.params = {"size": 64}

    mte2_1 = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v0", op_id="mte2_1")
    mte2_1.rank = 0
    mte2_1.aiv_idx = 0
    mte2_1.params = {"size": 64}

    mte3_0 = Operation("OP_COPY_UB2GM", level="hardware", kernel_id="r0_k0_v0", op_id="mte3_0")
    mte3_0.rank = 0
    mte3_0.aiv_idx = 0
    mte3_0.params = {"size": 64}

    mapped = [
        map_operation(barrier, seq=0),
        map_operation(mte2_0, seq=1),
        map_operation(mte2_1, seq=2),
        map_operation(mte3_0, seq=3),
    ]
    infer_dependencies(mapped)

    barrier_eid = mapped[0]["event_id"]
    assert barrier_eid in mapped[1]["deps"]  # MTE2 lane 首个事件依赖 gate
    assert barrier_eid not in mapped[2]["deps"]  # 同 lane 后续事件不重复挂 gate
    assert barrier_eid in mapped[3]["deps"]  # MTE3 lane 首个事件同样依赖 gate


def test_barrier_wait_depends_on_all_rank_notifies_same_occurrence():
    notify_r0 = Operation("OP_BARRIER_NOTIFY", level="hardware", kernel_id="r0_k0_v0", op_id="notify_r0")
    notify_r0.rank = 0
    notify_r0.aiv_idx = 0
    notify_r0.params = {"team": "WORLD", "vec": False}

    notify_r1 = Operation("OP_BARRIER_NOTIFY", level="hardware", kernel_id="r1_k0_v0", op_id="notify_r1")
    notify_r1.rank = 1
    notify_r1.aiv_idx = 0
    notify_r1.params = {"team": "WORLD", "vec": False}

    wait_r0 = Operation("OP_BARRIER_WAIT", level="hardware", kernel_id="r0_k0_v0", op_id="wait_r0")
    wait_r0.rank = 0
    wait_r0.aiv_idx = 0
    wait_r0.params = {"team": "WORLD", "vec": False}

    wait_r1 = Operation("OP_BARRIER_WAIT", level="hardware", kernel_id="r1_k0_v0", op_id="wait_r1")
    wait_r1.rank = 1
    wait_r1.aiv_idx = 0
    wait_r1.params = {"team": "WORLD", "vec": False}

    mapped = [
        map_operation(notify_r0, seq=0),
        map_operation(notify_r1, seq=1),
        map_operation(wait_r0, seq=2),
        map_operation(wait_r1, seq=3),
    ]
    infer_dependencies(mapped)

    assert mapped[0]["event_id"] in mapped[2]["deps"]
    assert mapped[1]["event_id"] in mapped[2]["deps"]
    assert mapped[0]["event_id"] in mapped[3]["deps"]
    assert mapped[1]["event_id"] in mapped[3]["deps"]


def test_cross_core_wait_consumes_one_set_counter_token():
    set_0 = Operation(
        "OP_ASCENDC_CROSS_CORE_SET_FLAG",
        level="hardware",
        kernel_id="r0_k0_v0",
        op_id="set0",
    )
    set_0.rank = 0
    set_0.aiv_idx = 0
    set_0.params = {"channel": 0x2, "value": 7}

    set_1 = Operation(
        "OP_ASCENDC_CROSS_CORE_SET_FLAG",
        level="hardware",
        kernel_id="r0_k0_v0",
        op_id="set1",
    )
    set_1.rank = 0
    set_1.aiv_idx = 0
    set_1.params = {"channel": 0x2, "value": 7}

    wait_0 = Operation(
        "OP_ASCENDC_CROSS_CORE_WAIT_FLAG",
        level="hardware",
        kernel_id="r0_k0_v1",
        op_id="wait0",
    )
    wait_0.rank = 0
    wait_0.aiv_idx = 1
    wait_0.params = {"channel": 0x2, "value": 7}

    wait_1 = Operation(
        "OP_ASCENDC_CROSS_CORE_WAIT_FLAG",
        level="hardware",
        kernel_id="r0_k0_v1",
        op_id="wait1",
    )
    wait_1.rank = 0
    wait_1.aiv_idx = 1
    wait_1.params = {"channel": 0x2, "value": 7}

    mapped = [
        map_operation(set_0, seq=0),
        map_operation(set_1, seq=1),
        map_operation(wait_0, seq=2),
        map_operation(wait_1, seq=3),
    ]
    infer_dependencies(mapped)

    # wait_0 对应第一个 set，不应直接依赖第二个 set。
    assert mapped[0]["event_id"] in mapped[2]["deps"]
    assert mapped[1]["event_id"] not in mapped[2]["deps"]
