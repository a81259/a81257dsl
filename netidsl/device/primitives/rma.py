"""RMA 原语"""

from __future__ import annotations

from typing import Optional, Union
from netidsl.core.operation import Operation
from netidsl.core.buffer import Buffer
from netidsl.device.kernel import get_kernel_context
from netidsl.device.validation import validate_pe, validate_size
from netidsl.device.async_handle import AsyncHandle

SUPPORTED_RMA_ENGINES = {"MTE", "SDMA", "RDMA"}


def _get_host_context():
    """获取 Host 上下文（从全局变量）"""
    import netidsl as nl
    return nl._host_context


def _require_kernel_context():
    ctx = get_kernel_context()
    if ctx is None:
        raise RuntimeError("RMA primitives must be called inside a @kernel function via launch_kernel().")
    return ctx


def _raw_addr(addr: Union[int, Buffer]) -> int:
    return addr.addr if isinstance(addr, Buffer) else addr


def _global_addr_for_pe(addr: Union[int, Buffer], pe: int) -> int:
    host_ctx = _get_host_context()
    return host_ctx.address_translator.resolve_for_pe(_raw_addr(addr), pe)


def _normalize_rma_engine(engine: object) -> str:
    if engine is None:
        raise ValueError("RMA engine is required. Please specify engine='MTE' | 'SDMA' | 'RDMA'.")
    normalized = str(engine).strip().upper()
    if normalized not in SUPPORTED_RMA_ENGINES:
        raise ValueError(
            "Unsupported RMA engine: {0}. Expected one of: {1}.".format(
                engine, ", ".join(sorted(SUPPORTED_RMA_ENGINES))
            )
        )
    return normalized


def put(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int, engine: str) -> None:
    """阻塞写入, 等价 `put_nbi + quiet`。

    地址语义:
        dst: 目标对称地址模板（逻辑地址, 不是远端物理地址）。
        src: 源对称地址模板。
        pe: 目标 PE, 内部用 `(dst, pe)` 解析远端地址。
        engine: 显式指定通信引擎（MTE/SDMA/RDMA）。
    """
    put_nbi(dst, src, size, pe, engine)
    quiet()


def putmem(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int, engine: str) -> None:
    """阻塞写入, 与 `put` 语义一致。"""
    put(dst, src, size, pe, engine)


def put_nbi(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int, engine: str) -> AsyncHandle:
    """非阻塞写入。

    地址语义:
        dst: 目标对称地址模板。
        src: 源对称地址模板。
        pe: 目标 PE。内部解析为:
            - remote_dst = resolve(dst, pe)
            - local_src = resolve(src, 当前 rank)
        engine: 显式指定通信引擎（MTE/SDMA/RDMA）。
    """
    from netidsl.device.kernel import KernelContext
    from netidsl.host.context import HostContext

    ctx: Optional[KernelContext] = _require_kernel_context()
    host_ctx: HostContext = _get_host_context()
    validate_size(size)
    validate_pe(pe, host_ctx.nranks)
    normalized_engine = _normalize_rma_engine(engine)

    dst_addr: int = _raw_addr(dst)
    src_addr: int = _raw_addr(src)
    local_src_addr: int = host_ctx.address_translator.resolve_for_pe(src_addr, ctx.rank)
    remote_dst_addr: int = host_ctx.address_translator.resolve_for_pe(dst_addr, pe)

    ctx.record_operation(Operation(
        op_type='OP_PUT_NBI',
        level='primitive',
        kernel_id=ctx.kernel_id,
        dst=remote_dst_addr,
        src=local_src_addr,
        size=size,
        pe=pe,
        engine=normalized_engine
    ))

    # 调用引擎
    if normalized_engine == 'MTE':
        from netidsl.device.engines.mte import mte_put
        mte_put(
            remote_dst_addr,
            local_src_addr,
            size,
            remote_dst_addr,
            ctx.aiv_idx % 8,
            host_ctx.hw_config.ub_dma_max_size,
            pe,
        )
    elif normalized_engine == 'SDMA':
        from netidsl.device.engines.sdma import sdma_post_send
        sdma_post_send(remote_dst_addr, local_src_addr, size, pe)
        host_ctx.track_sdma_op(pe)
    elif normalized_engine == 'RDMA':
        from netidsl.device.engines.rdma import rdma_write
        rdma_write(remote_dst_addr, local_src_addr, size, pe)
        host_ctx.track_rdma_op(pe, qp_idx=0)

    handle = host_ctx.register_async(normalized_engine, pe, qp_idx=0)
    return handle


def putmem_signal_nbi(
    dst: Union[int, Buffer],
    src: Union[int, Buffer],
    size: int,
    sig_addr: Union[int, Buffer],
    signal: int,
    sig_op: str,
    pe: int,
    engine: str,
) -> None:
    """非阻塞写入并发送信号。

    地址语义:
        dst/src: 对称地址模板。
        sig_addr: 信号槽的对称地址模板。
        pe: 目标 PE, `dst/sig_addr` 都按该 PE 解析。
        engine: 显式指定通信引擎（MTE/SDMA/RDMA）。
    """
    ctx = _require_kernel_context()
    host_ctx = _get_host_context()
    validate_size(size)
    validate_pe(pe, host_ctx.nranks)
    normalized_engine = _normalize_rma_engine(engine)
    op = str(sig_op).upper()
    if op not in ('SET', 'ADD'):
        raise ValueError(f"Unsupported sig_op: {sig_op}. Expected 'SET' or 'ADD'.")

    dst_addr: int = _raw_addr(dst)
    src_addr: int = _raw_addr(src)
    local_src_addr: int = _global_addr_for_pe(src_addr, ctx.rank)
    remote_dst_addr: int = _global_addr_for_pe(dst_addr, pe)
    remote_sig_addr: int = _global_addr_for_pe(sig_addr, pe)
    ctx.record_operation(Operation(
        op_type='OP_PUTMEM_SIGNAL_NBI',
        level='primitive',
        kernel_id=ctx.kernel_id,
        dst=remote_dst_addr,
        src=local_src_addr,
        size=size,
        sig_addr=remote_sig_addr,
        signal=signal,
        sig_op=op,
        pe=pe,
        engine=normalized_engine
    ))

    put_nbi(dst, src, size, pe, normalized_engine)
    if op == 'SET':
        from netidsl.device.primitives.signal import signal_set
        signal_set(sig_addr, signal, pe)
    else:
        from netidsl.device.primitives.signal import signal_add
        signal_add(sig_addr, signal, pe)


def putmem_signal(
    dst: Union[int, Buffer],
    src: Union[int, Buffer],
    size: int,
    sig_addr: Union[int, Buffer],
    signal: int,
    sig_op: str,
    pe: int,
    engine: str,
) -> None:
    """阻塞写入并发送信号, 等价 `putmem_signal_nbi + quiet`。"""
    putmem_signal_nbi(dst, src, size, sig_addr, signal, sig_op, pe, engine)
    quiet()


def get(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int, engine: str) -> None:
    """阻塞读取, 等价 `get_nbi + quiet`。

    地址语义:
        dst: 本地目标对称地址模板。
        src: 远端源对称地址模板（同一逻辑 offset）。
        pe: 远端源 PE, 内部用 `(src, pe)` 解析远端地址。
        engine: 显式指定通信引擎（MTE/SDMA/RDMA）。
    """
    get_nbi(dst, src, size, pe, engine)
    quiet()


def getmem(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int, engine: str) -> None:
    """阻塞读取, 与 `get` 语义一致。"""
    get(dst, src, size, pe, engine)


def get_nbi(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int, engine: str) -> AsyncHandle:
    """非阻塞读取。

    地址语义:
        dst: 本地目标对称地址模板。
        src: 远端源对称地址模板。
        pe: 远端源 PE。内部解析为:
            - local_dst = resolve(dst, 当前 rank)
            - remote_src = resolve(src, pe)
        engine: 显式指定通信引擎（MTE/SDMA/RDMA）。
    """
    from netidsl.device.kernel import KernelContext
    from netidsl.host.context import HostContext

    ctx: Optional[KernelContext] = _require_kernel_context()
    host_ctx: HostContext = _get_host_context()
    validate_size(size)
    validate_pe(pe, host_ctx.nranks)
    normalized_engine = _normalize_rma_engine(engine)

    dst_addr: int = _raw_addr(dst)
    src_addr: int = _raw_addr(src)
    local_dst_addr: int = host_ctx.address_translator.resolve_for_pe(dst_addr, ctx.rank)
    remote_src_addr: int = host_ctx.address_translator.resolve_for_pe(src_addr, pe)

    ctx.record_operation(Operation(
        op_type='OP_GET_NBI',
        level='primitive',
        kernel_id=ctx.kernel_id,
        dst=local_dst_addr,
        src=remote_src_addr,
        size=size,
        pe=pe,
        engine=normalized_engine
    ))

    # 调用引擎
    if normalized_engine == 'MTE':
        from netidsl.device.engines.mte import mte_get
        mte_get(
            local_dst_addr,
            remote_src_addr,
            size,
            remote_src_addr,
            ctx.aiv_idx % 8,
            host_ctx.hw_config.ub_dma_max_size,
            pe,
        )
    elif normalized_engine == 'SDMA':
        from netidsl.device.engines.sdma import sdma_post_send
        sdma_post_send(local_dst_addr, remote_src_addr, size, pe)
        host_ctx.track_sdma_op(pe)
    elif normalized_engine == 'RDMA':
        from netidsl.device.engines.rdma import rdma_read
        rdma_read(local_dst_addr, remote_src_addr, size, pe)
        host_ctx.track_rdma_op(pe, qp_idx=0)

    handle = host_ctx.register_async(normalized_engine, pe, qp_idx=0)
    return handle


def quiet(handle: Optional[AsyncHandle] = None, pe: Optional[int] = None, engine: Optional[str] = None) -> None:
    """等待所有异步操作完成"""
    from netidsl.device.primitives.sync import pipe_barrier
    from netidsl.hardware.events import HardwareEvents
    from netidsl.device.kernel import KernelContext

    ctx: Optional[KernelContext] = _require_kernel_context()
    host_ctx = _get_host_context()
    quiet_op = Operation(
        op_type='OP_QUIET',
        level='primitive',
        kernel_id=ctx.kernel_id,
        op_id=ctx.alloc_op_id(),
    )
    prev_parent = ctx.current_primitive_op_id
    ctx.current_primitive_op_id = quiet_op.op_id

    # 1. 本地流水线同步（对应 PipeBarrier<PIPE_ALL>）
    pipe_barrier()

    # 2. scoped quiet: 优先按 handle/filter 定位目标异步流。
    if handle is not None:
        targets = [handle]
    elif pe is not None or engine is not None:
        targets = host_ctx.query_async(engine=engine, pe=pe)
    else:
        targets = host_ctx.query_async()

    rdma_targets = set()
    sdma_targets = set()
    for item in targets:
        if item.engine == "RDMA":
            rdma_targets.add((item.pe, item.qp_idx))
        elif item.engine == "SDMA":
            sdma_targets.add(item.pe)

    # 兼容无句柄历史路径: 全量 quiet 时回退到 op 扫描。
    if handle is None and pe is None and engine is None and not rdma_targets:
        for op in ctx.operations:
            if op.op_type == "OP_RDMA_POST_SEND" and "pe" in op.params:
                rdma_targets.add((int(op.params["pe"]), int(op.params.get("qp_idx", 0))))
            if op.op_type == "OP_SDMA_POST_SEND" and "pe" in op.params:
                sdma_targets.add(int(op.params["pe"]))

    for target_pe, target_qp in rdma_targets:
        from netidsl.device.engines.rdma import rdma_quiet
        rdma_quiet(target_pe, qp_idx=target_qp)
    for target_pe in sdma_targets:
        from netidsl.hardware.sdma_ops import SDMAOps
        SDMAOps.poll_cq(target_pe)

    if handle is not None or pe is not None or engine is not None:
        host_ctx.consume_async(targets)
    else:
        host_ctx.consume_async()

    # 3. 缓存刷新（对应 dcci_entire_cache）
    HardwareEvents.cache_flush()
    ctx.current_primitive_op_id = prev_parent
    ctx.record_operation(quiet_op)


def sdma_put_nbi(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int) -> None:
    """显式 SDMA put_nbi。"""
    ctx = _require_kernel_context()
    host_ctx = _get_host_context()
    dst_addr: int = _raw_addr(dst)
    src_addr: int = _raw_addr(src)
    remote_addr: int = host_ctx.address_translator.resolve_for_pe(dst_addr, pe)
    local_src_addr: int = host_ctx.address_translator.resolve_for_pe(src_addr, ctx.rank)
    ctx.record_operation(Operation(
        op_type='OP_SDMA_PUT_NBI',
        level='primitive',
        kernel_id=ctx.kernel_id,
        dst=remote_addr,
        src=local_src_addr,
        size=size,
        pe=pe,
    ))
    from netidsl.device.engines.sdma import sdma_post_send
    sdma_post_send(remote_addr, local_src_addr, size, pe)
    host_ctx.track_sdma_op(pe)


def sdma_get_nbi(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int) -> None:
    """显式 SDMA get_nbi。"""
    ctx = _require_kernel_context()
    host_ctx = _get_host_context()
    dst_addr: int = _raw_addr(dst)
    src_addr: int = _raw_addr(src)
    remote_addr: int = host_ctx.address_translator.resolve_for_pe(src_addr, pe)
    local_dst_addr: int = host_ctx.address_translator.resolve_for_pe(dst_addr, ctx.rank)
    ctx.record_operation(Operation(
        op_type='OP_SDMA_GET_NBI',
        level='primitive',
        kernel_id=ctx.kernel_id,
        dst=local_dst_addr,
        src=remote_addr,
        size=size,
        pe=pe,
    ))
    from netidsl.device.engines.sdma import sdma_post_send
    sdma_post_send(local_dst_addr, remote_addr, size, pe)
    host_ctx.track_sdma_op(pe)


def sdma_quiet() -> None:
    """显式 SDMA quiet。"""
    from netidsl.device.primitives.sync import pipe_barrier
    from netidsl.hardware.events import HardwareEvents

    ctx = _require_kernel_context()
    host_ctx = _get_host_context()
    ctx.record_operation(Operation(
        op_type='OP_SDMA_QUIET',
        level='primitive',
        kernel_id=ctx.kernel_id,
    ))
    from netidsl.hardware.sdma_ops import SDMAOps
    for target_pe in sorted(host_ctx.sdma_pending_pes):
        SDMAOps.poll_cq(target_pe)
    host_ctx.sdma_pending_pes.clear()
    pipe_barrier()
    HardwareEvents.cache_flush()


def roce_put_nbi(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int, qp_idx: int = 0) -> None:
    """显式 RDMA put_nbi。"""
    ctx = _require_kernel_context()
    host_ctx = _get_host_context()
    dst_addr: int = _raw_addr(dst)
    src_addr: int = _raw_addr(src)
    remote_addr: int = host_ctx.address_translator.resolve_for_pe(dst_addr, pe)
    local_src_addr: int = host_ctx.address_translator.resolve_for_pe(src_addr, ctx.rank)
    ctx.record_operation(Operation(
        op_type='OP_ROCE_PUT_NBI',
        level='primitive',
        kernel_id=ctx.kernel_id,
        dst=remote_addr,
        src=local_src_addr,
        size=size,
        pe=pe,
        qp_idx=qp_idx,
    ))
    from netidsl.device.engines.rdma import rdma_write
    rdma_write(remote_addr, local_src_addr, size, pe, qp_idx=qp_idx)


def roce_get_nbi(dst: Union[int, Buffer], src: Union[int, Buffer], size: int, pe: int, qp_idx: int = 0) -> None:
    """显式 RDMA get_nbi。"""
    ctx = _require_kernel_context()
    host_ctx = _get_host_context()
    dst_addr: int = _raw_addr(dst)
    src_addr: int = _raw_addr(src)
    remote_addr: int = host_ctx.address_translator.resolve_for_pe(src_addr, pe)
    local_dst_addr: int = host_ctx.address_translator.resolve_for_pe(dst_addr, ctx.rank)
    ctx.record_operation(Operation(
        op_type='OP_ROCE_GET_NBI',
        level='primitive',
        kernel_id=ctx.kernel_id,
        dst=local_dst_addr,
        src=remote_addr,
        size=size,
        pe=pe,
        qp_idx=qp_idx,
    ))
    from netidsl.device.engines.rdma import rdma_read
    rdma_read(local_dst_addr, remote_addr, size, pe, qp_idx=qp_idx)


def handle_wait(pe: int, qp_idx: int = 0) -> None:
    """等待 RDMA handle 完成。"""
    ctx = _require_kernel_context()
    ctx.record_operation(Operation(
        op_type='OP_HANDLE_WAIT',
        level='primitive',
        kernel_id=ctx.kernel_id,
        pe=pe,
        qp_idx=qp_idx,
    ))
    from netidsl.device.engines.rdma import rdma_quiet
    rdma_quiet(pe, qp_idx=qp_idx)
