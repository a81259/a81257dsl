import netidsl as nl


def test_quiet_with_handle_only_waits_target_flow() -> None:
    nl.init(rank=0, nranks=3)
    nl.config_hardware(multi_rank_simulation=False)
    src = nl.malloc(64)
    dst = nl.malloc(64)

    @nl.kernel
    def k():
        h0 = nl.put_nbi(dst, src, 32, pe=1, engine="RDMA")
        _ = nl.put_nbi(dst, src, 32, pe=2, engine="RDMA")
        nl.quiet(handle=h0)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    polls = [op for op in ops if op.op_type == "OP_RDMA_POLL_CQ"]
    assert len(polls) == 1
    assert polls[0].params["pe"] == 1
    nl.finalize()
