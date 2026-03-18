"""SDMA 引擎实现"""

from netidsl.hardware.sdma_ops import SDMAOps


def sdma_post_send(dst_addr: int, src_addr: int, size: int, pe: int) -> None:
    """SDMA post_send：由硬件层细化操作链。"""
    SDMAOps.post_send(dst_addr, src_addr, size, pe)
