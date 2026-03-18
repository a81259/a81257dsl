from netidsl.core.operation import Operation
from netidsl.simulator.op_mapper import map_operation


def test_map_rdma_ring_db_to_rdma_lane() -> None:
    op = Operation("OP_RDMA_RING_DOORBELL", level="hardware", kernel_id="r0_k0_v0")
    op.rank = 0
    op.aiv_idx = 0
    op.params = {"pe": 1, "qp_idx": 0}
    ev = map_operation(op, seq=0)
    assert ev["engine"] == "RDMA"
    assert ev["lane_id"] == "r0.aiv0.rdma"
