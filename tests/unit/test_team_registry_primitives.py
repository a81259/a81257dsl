import netidsl as nl


def test_team_handle_translate_and_barrier_metadata() -> None:
    nl.init(rank=1, nranks=4)
    team_a = nl.create_team("A", [1, 3])
    team_b = nl.create_team("B", [0, 1, 2])

    assert nl.team_my_pe(team_a) == 0
    assert nl.team_n_pes(team_a) == 2
    assert nl.team_translate_pe(team_a, 0, team_b) == 1

    @nl.kernel
    def k():
        nl.barrier(team=team_a)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    barrier = next(op for op in ops if op.op_type == "OP_BARRIER_TEAM")
    assert barrier.params["team"] == "A"
    assert barrier.params["team_members"] == [1, 3]
    nl.finalize()


def test_team_sync_records_team_metadata() -> None:
    nl.init(rank=1, nranks=4)
    team = nl.create_team("A", [1, 3])

    @nl.kernel
    def k():
        nl.sync(team=team)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    sync_op = next(op for op in ops if op.op_type == "OP_SYNC_TEAM")
    hw_sync = next(
        op
        for op in ops
        if op.op_type == "OP_ASCENDC_SYNCALL" and op.parent_op_id == sync_op.op_id
    )
    assert sync_op.params["team"] == "A"
    assert sync_op.params["team_members"] == [1, 3]
    assert hw_sync.params["sync_group"] == "team:A"
    assert hw_sync.params["team"] == "A"
    assert hw_sync.params["team_members"] == [1, 3]
    nl.finalize()
