"""内存复制操作"""

from typing import Union, Optional
from netidsl.core.operation import Operation

# UB 基地址（参考 SHMEM: ACLSHMEM_INTERNAL_UB_BUF_START_ADDR = 188 * 1024）
UB_BASE_ADDR = 188 * 1024


class MemoryOps:
    """内存复制操作（硬件级）"""

    @staticmethod
    def copy_gm2ub(dst_ub: Union[str, int], src_gm: int, size: int, pe: Optional[int] = None) -> None:
        """GM → UB 复制（MTE2）"""
        from netidsl.device.kernel import get_kernel_context
        ctx = get_kernel_context()
        # 将 UB 字符串转换为真实地址
        ub_addr = UB_BASE_ADDR if dst_ub == 'UB' else dst_ub
        ctx.record_operation(Operation(
            'OP_COPY_GM2UB', level='hardware', kernel_id=ctx.kernel_id, dst=ub_addr, src=src_gm, size=size, pe=pe
        ))

    @staticmethod
    def copy_ub2gm(dst_gm: int, src_ub: Union[str, int], size: int, pe: Optional[int] = None) -> None:
        """UB → GM 复制（MTE3）"""
        from netidsl.device.kernel import get_kernel_context
        ctx = get_kernel_context()
        # 将 UB 字符串转换为真实地址
        ub_addr = UB_BASE_ADDR if src_ub == 'UB' else src_ub
        ctx.record_operation(Operation(
            'OP_COPY_UB2GM', level='hardware', kernel_id=ctx.kernel_id, dst=dst_gm, src=ub_addr, size=size, pe=pe
        ))
