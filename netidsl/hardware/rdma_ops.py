"""RDMA 硬件操作（对应 SHMEM 源码）"""

from netidsl.core.operation import Operation
from netidsl.device.kernel import get_kernel_context


class RDMAOps:
    """RDMA 硬件级操作"""

    @staticmethod
    def post_send(remote_addr: int, local_addr: int, pe: int, opcode: str, size: int, qp_idx: int = 0) -> None:
        """
        提交 WQE 到 SQ + 敲 doorbell
        对应 aclshmemi_rdma_post_send()

        模拟流程：
        1. 读 GM[head_addr] 获取当前 head
        2. 更新 GM[head_addr] = head + 1
        3. 记录操作
        """
        ctx = get_kernel_context()

        # 读 head 指针
        head_addr = ctx.rdma_head_addrs.get((pe, qp_idx))
        if head_addr is None:
            raise RuntimeError(f"RDMA head address not initialized for PE {pe}, QP {qp_idx}")

        head = ctx.gm_state.read_pointer(head_addr)

        # 更新 head（模拟硬件 head++）
        ctx.gm_state.write_pointer(head_addr, head + 1)

        # 细化 L3 链: build WQE -> post_send -> write_head -> ring doorbell
        ctx.record_operation(Operation(
            op_type='OP_RDMA_BUILD_WQE',
            level='hardware',
            kernel_id=ctx.kernel_id,
            remote_addr=remote_addr,
            local_addr=local_addr,
            opcode=opcode,
            size=size,
            qp_idx=qp_idx,
            head=head,
            pe=pe
        ))

        # 保留兼容 op, 供现有测试与映射继续使用
        ctx.record_operation(Operation(
            op_type='OP_RDMA_POST_SEND',
            level='hardware',
            kernel_id=ctx.kernel_id,
            remote_addr=remote_addr,
            local_addr=local_addr,
            opcode=opcode,  # 'WRITE' or 'READ'
            size=size,
            qp_idx=qp_idx,
            head=head,
            pe=pe
        ))

        ctx.record_operation(Operation(
            op_type='OP_RDMA_WRITE_HEAD',
            level='hardware',
            kernel_id=ctx.kernel_id,
            qp_idx=qp_idx,
            head_old=head,
            head_new=head + 1,
            pe=pe
        ))

        ctx.record_operation(Operation(
            op_type='OP_RDMA_RING_DOORBELL',
            level='hardware',
            kernel_id=ctx.kernel_id,
            qp_idx=qp_idx,
            head=head + 1,
            pe=pe
        ))

    @staticmethod
    def poll_cq(pe: int, qp_idx: int) -> None:
        """
        轮询 CQE 直到 head
        对应 aclshmemi_roce_poll_cq()

        模拟流程：
        1. 读 GM[head_addr] 获取期望的 head
        2. 读 GM[tail_addr] 获取当前 tail
        3. 更新 GM[tail_addr] = head（模拟轮询完成）
        4. 记录操作
        """
        ctx = get_kernel_context()

        # 读 head（期望值）
        head_addr = ctx.rdma_head_addrs.get((pe, qp_idx))
        if head_addr is None:
            raise RuntimeError(f"RDMA head address not initialized for PE {pe}, QP {qp_idx}")

        expect_head = ctx.gm_state.read_pointer(head_addr)

        # 读 tail（当前值）
        tail_addr = ctx.rdma_tail_addrs.get((pe, qp_idx))
        if tail_addr is None:
            raise RuntimeError(f"RDMA tail address not initialized for PE {pe}, QP {qp_idx}")

        tail = ctx.gm_state.read_pointer(tail_addr)

        # 更新 tail（模拟轮询完成）
        ctx.gm_state.write_pointer(tail_addr, expect_head)

        # 记录操作
        ctx.record_operation(Operation(
            op_type='OP_RDMA_POLL_CQ',
            level='hardware',
            kernel_id=ctx.kernel_id,
            qp_idx=qp_idx,
            tail=tail,
            expect_head=expect_head,
            pe=pe
        ))
