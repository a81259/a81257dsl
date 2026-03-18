import netidsl as nl


def test_cross_rank_sync_default_no_assume_fields() -> None:
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        nl.cross_rank_sync(0x1000, rank_size=2, rank=0, count=1)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    wait = next(op for op in ops if op.op_type == "OP_SIGNAL_WAIT_UNTIL")
    assert wait.params.get("assume_satisfied") is None
    assert wait.params.get("assume_source") is None
    nl.finalize()
