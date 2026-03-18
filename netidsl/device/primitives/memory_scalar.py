"""GM 标量访问与缓存原语"""

from __future__ import annotations

from typing import Optional, Tuple, Union

from netidsl.core.buffer import Buffer
from netidsl.core.operation import Operation
from netidsl.device.kernel import get_kernel_context


def _get_host_context():
    import netidsl as nl
    return nl._host_context


def _resolve_addr_meta(
    addr: Union[int, Buffer],
    pe: Optional[int],
    local_rank: int,
) -> Tuple[int, int, Optional[int]]:
    raw_addr = addr.addr if isinstance(addr, Buffer) else addr
    host_ctx = _get_host_context()
    owner_pe = local_rank if pe is None else pe
    resolved_addr = host_ctx.address_translator.resolve_for_pe(raw_addr, owner_pe)

    owner_base = host_ctx.p2p_heap_bases.get(owner_pe)
    sig_offset = None
    if (
        owner_base is not None
        and host_ctx.heap_offset > 0
        and owner_base <= resolved_addr < owner_base + host_ctx.heap_offset
    ):
        sig_offset = int(resolved_addr - owner_base)
    return int(resolved_addr), int(owner_pe), sig_offset


def gm_store(addr: Union[int, Buffer], value: int, pe: Optional[int] = None) -> None:
    """向 GM 地址写入标量值。

    语义对齐 reference sync_util.h 的 gm_store，用于同步计数/标志。
    """
    ctx = get_kernel_context()
    resolved_addr, owner_pe, sig_offset = _resolve_addr_meta(addr, pe, ctx.rank)
    ctx.gm_state.write_pointer(resolved_addr, value)
    ctx.record_operation(Operation(
        op_type='OP_GM_STORE',
        level='primitive',
        kernel_id=ctx.kernel_id,
        addr=resolved_addr,
        resolved_addr=resolved_addr,
        sig_addr=resolved_addr,
        sig_owner_pe=owner_pe,
        sig_offset=sig_offset,
        value=value,
        pe=pe,
    ))
    ctx.record_operation(Operation(
        op_type='OP_GM_STORE',
        level='hardware',
        kernel_id=ctx.kernel_id,
        addr=resolved_addr,
        resolved_addr=resolved_addr,
        sig_addr=resolved_addr,
        sig_owner_pe=owner_pe,
        sig_offset=sig_offset,
        value=value,
        pe=pe,
    ))


def gm_load(addr: Union[int, Buffer], pe: Optional[int] = None) -> int:
    """从 GM 地址读取标量值。

    语义对齐 reference sync_util.h 的 gm_load，用于轮询同步状态。
    """
    ctx = get_kernel_context()
    resolved_addr, owner_pe, sig_offset = _resolve_addr_meta(addr, pe, ctx.rank)
    value = ctx.gm_state.read_pointer(resolved_addr)
    ctx.record_operation(Operation(
        op_type='OP_GM_LOAD',
        level='primitive',
        kernel_id=ctx.kernel_id,
        addr=resolved_addr,
        resolved_addr=resolved_addr,
        sig_addr=resolved_addr,
        sig_owner_pe=owner_pe,
        sig_offset=sig_offset,
        value=value,
        pe=pe,
    ))
    ctx.record_operation(Operation(
        op_type='OP_GM_LOAD',
        level='hardware',
        kernel_id=ctx.kernel_id,
        addr=resolved_addr,
        resolved_addr=resolved_addr,
        sig_addr=resolved_addr,
        sig_owner_pe=owner_pe,
        sig_offset=sig_offset,
        value=value,
        pe=pe,
    ))
    return value


def cache_line_invalidate(addr: Union[int, Buffer], pe: Optional[int] = None) -> None:
    """缓存行失效建模（对应 dcci 单行语义）。

    与 gm_load/gm_store 组合，用于表达跨 rank 软件 barrier 的可见性要求。
    """
    ctx = get_kernel_context()
    resolved_addr, owner_pe, sig_offset = _resolve_addr_meta(addr, pe, ctx.rank)
    ctx.record_operation(Operation(
        op_type='OP_CACHE_LINE_INVALIDATE',
        level='hardware',
        kernel_id=ctx.kernel_id,
        addr=resolved_addr,
        resolved_addr=resolved_addr,
        sig_addr=resolved_addr,
        sig_owner_pe=owner_pe,
        sig_offset=sig_offset,
        pe=pe,
    ))


def int_p(addr: Union[int, Buffer], value: int, pe: int) -> None:
    """typed p: int 写远端。"""
    gm_store(addr, int(value), pe=pe)


def int_g(addr: Union[int, Buffer], pe: int) -> int:
    """typed g: int 读远端。"""
    return int(gm_load(addr, pe=pe))


def long_p(addr: Union[int, Buffer], value: int, pe: int) -> None:
    """typed p: long 写远端。"""
    gm_store(addr, int(value), pe=pe)


def long_g(addr: Union[int, Buffer], pe: int) -> int:
    """typed g: long 读远端。"""
    return int(gm_load(addr, pe=pe))


def float_p(addr: Union[int, Buffer], value: float, pe: int) -> None:
    """typed p: float 写远端。"""
    gm_store(addr, float(value), pe=pe)


def float_g(addr: Union[int, Buffer], pe: int) -> float:
    """typed g: float 读远端。"""
    return float(gm_load(addr, pe=pe))
