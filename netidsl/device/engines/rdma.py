"""RDMA 引擎实现"""

from netidsl.hardware.rdma_ops import RDMAOps


def rdma_write(dst_addr: int, src_addr: int, size: int, pe: int, qp_idx: int = 0) -> None:
    """RDMA write = post_send(WRITE)"""
    RDMAOps.post_send(dst_addr, src_addr, pe, 'WRITE', size, qp_idx)


def rdma_read(dst_addr: int, src_addr: int, size: int, pe: int, qp_idx: int = 0) -> None:
    """RDMA read = post_send(READ)"""
    RDMAOps.post_send(src_addr, dst_addr, pe, 'READ', size, qp_idx)


def rdma_quiet(pe: int, qp_idx: int = 0) -> None:
    """等待指定 PE 的 RDMA 操作完成"""
    RDMAOps.poll_cq(pe, qp_idx)

