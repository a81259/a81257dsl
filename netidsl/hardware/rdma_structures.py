"""RDMA 数据结构（对应 SHMEM 源码）"""

from dataclasses import dataclass


@dataclass
class RDMAInfo:
    """对应 ACLSHMEMAIVRDMAInfo"""
    qp_num: int
    sq_ptr: int
    scq_ptr: int
    mem_ptr: int


@dataclass
class WQContext:
    """对应 ACLSHMEMWQCtx"""
    buf_addr: int
    wqe_size: int
    depth: int
    head_addr: int
    tail_addr: int
    db_addr: int
    db_mode: str  # 'HW_DB' or 'SW_DB'
    wqn: int
    sl: int


@dataclass
class CQContext:
    """对应 ACLSHMEMCQCtx"""
    buf_addr: int
    cqe_size: int
    depth: int
    tail_addr: int
    db_addr: int
    db_mode: str  # 'HW_DB' or 'SW_DB'
    cqn: int


@dataclass
class MemInfo:
    """对应 ACLSHMEMmemInfo"""
    lkey: int
    rkey: int
