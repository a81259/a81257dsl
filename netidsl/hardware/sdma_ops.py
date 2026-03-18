"""SDMA 硬件操作（队列级拆解）。"""

from netidsl.core.operation import Operation
from netidsl.device.kernel import get_kernel_context


class SDMAOps:
    """SDMA 硬件级操作"""

    @staticmethod
    def post_send(dst_addr: int, src_addr: int, size: int, pe: int) -> None:
        ctx = get_kernel_context()
        ctx.record_operation(Operation(
            op_type='OP_SDMA_PREPARE_SQE',
            level='hardware',
            kernel_id=ctx.kernel_id,
            dst=dst_addr,
            src=src_addr,
            size=size,
            pe=pe,
        ))
        # 兼容现有测试
        ctx.record_operation(Operation(
            op_type='OP_SDMA_POST_SEND',
            level='hardware',
            kernel_id=ctx.kernel_id,
            dst=dst_addr,
            src=src_addr,
            size=size,
            pe=pe,
        ))
        ctx.record_operation(Operation(
            op_type='OP_SDMA_RING_DOORBELL',
            level='hardware',
            kernel_id=ctx.kernel_id,
            pe=pe,
        ))

    @staticmethod
    def poll_cq(pe: int) -> None:
        ctx = get_kernel_context()
        ctx.record_operation(Operation(
            op_type='OP_SDMA_POLL_CQ',
            level='hardware',
            kernel_id=ctx.kernel_id,
            pe=pe,
        ))
