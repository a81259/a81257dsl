import netidsl as nl


def test_rdma_l3_contains_wqe_head_doorbell_poll() -> None:
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)
    src = nl.malloc(128)
    dst = nl.malloc(128)

    @nl.kernel
    def k():
        nl.put_nbi(dst, src, 64, pe=1, engine="RDMA")
        nl.quiet()

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    types = [op.op_type for op in ops]
    assert "OP_RDMA_BUILD_WQE" in types
    assert "OP_RDMA_WRITE_HEAD" in types
    assert "OP_RDMA_RING_DOORBELL" in types
    assert "OP_RDMA_POLL_CQ" in types
    nl.finalize()
