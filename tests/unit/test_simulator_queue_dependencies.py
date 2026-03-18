from netidsl.simulator.op_mapper import infer_dependencies


def test_rdma_poll_depends_on_same_queue_ring_db() -> None:
    events = [
        {
            "event_id": "e0",
            "op_type": "OP_RDMA_RING_DOORBELL",
            "rank": 0,
            "aiv_idx": 0,
            "lane_id": "r0.aiv0.rdma",
            "engine": "RDMA",
            "params": {"pe": 1, "qp_idx": 0},
            "deps": [],
            "runtime_deps": [],
        },
        {
            "event_id": "e1",
            "op_type": "OP_RDMA_POLL_CQ",
            "rank": 0,
            "aiv_idx": 1,
            "lane_id": "r0.aiv1.rdma",
            "engine": "RDMA",
            "params": {"pe": 1, "qp_idx": 0},
            "deps": [],
            "runtime_deps": [],
        },
    ]
    out = infer_dependencies(events)
    assert "e0" in out[1]["runtime_deps"]
