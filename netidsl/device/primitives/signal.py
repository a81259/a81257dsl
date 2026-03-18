"""信号操作原语"""

from __future__ import annotations

from typing import Optional, Tuple, Union
from netidsl.core.buffer import Buffer
from netidsl.core.operation import Operation
from netidsl.device.kernel import get_kernel_context
from netidsl.device.validation import validate_cmp


def _get_host_context():
    import netidsl as nl
    return nl._host_context


def _raw_addr(sig_addr: Union[int, Buffer]) -> int:
    return sig_addr.addr if isinstance(sig_addr, Buffer) else sig_addr


def _signal_addr_meta(sig_addr: Union[int, Buffer], owner_pe: Optional[int]) -> Tuple[int, int, int, Optional[int]]:
    """返回 (sig_addr_actual, sig_owner_pe, resolved_addr, sig_offset)。"""
    host_ctx = _get_host_context()
    ctx = get_kernel_context()
    current_rank = ctx.rank if ctx is not None else host_ctx.rank
    raw = _raw_addr(sig_addr)
    prefix = int(raw) >> 40

    if owner_pe is None:
        prefix_owner = None
        if prefix > 0:
            for pe, base in host_ctx.p2p_heap_bases.items():
                if (int(base) >> 40) == prefix:
                    prefix_owner = pe
                    break

        # 全局地址前缀可直接确定 owner。
        if prefix_owner is not None:
            resolved_owner = prefix_owner
            sig_addr_actual = raw
        else:
            reversed_addr = host_ctx.address_translator.reverse_translate(raw)
            if reversed_addr is not None:
                resolved_owner, _ = reversed_addr
                sig_addr_actual = raw
            else:
                # 模板地址(prefix=0)在 wait 语义中默认绑定当前执行 rank。
                resolved_owner = current_rank
                sig_addr_actual = host_ctx.address_translator.resolve_for_pe(raw, resolved_owner)
    else:
        resolved_owner = owner_pe
        sig_addr_actual = host_ctx.address_translator.resolve_for_pe(raw, owner_pe)

    resolved_addr = sig_addr_actual
    owner_base = host_ctx.p2p_heap_bases.get(resolved_owner)
    sig_offset = None
    if (
        owner_base is not None
        and host_ctx.heap_offset > 0
        and owner_base <= sig_addr_actual < owner_base + host_ctx.heap_offset
    ):
        sig_offset = sig_addr_actual - owner_base
    return sig_addr_actual, resolved_owner, resolved_addr, sig_offset


def _compare(lhs: int, cmp: str, rhs: int) -> bool:
    op = cmp.upper()
    if op == 'EQ':
        return lhs == rhs
    if op == 'NE':
        return lhs != rhs
    if op == 'LT':
        return lhs < rhs
    if op == 'LE':
        return lhs <= rhs
    if op == 'GT':
        return lhs > rhs
    if op == 'GE':
        return lhs >= rhs
    raise ValueError(f"Unsupported comparator: {cmp}")


def signal_set(sig_addr: Union[int, Buffer], sig_value: int, pe: int) -> None:
    """设置信号值

    对应 SHMEM: aclshmemi_signal_set()

    地址语义:
        sig_addr: 信号槽的对称地址模板。
        pe: 信号 owner PE。内部用 `(sig_addr, pe)` 解析目标地址。
    """
    ctx = get_kernel_context()
    sig_addr_actual, sig_owner_pe, resolved_addr, sig_offset = _signal_addr_meta(sig_addr, owner_pe=pe)

    ctx.record_operation(Operation(
        op_type='OP_SIGNAL_SET',
        level='primitive',
        kernel_id=ctx.kernel_id,
        sig_addr=sig_addr_actual,
        sig_owner_pe=sig_owner_pe,
        sig_offset=sig_offset,
        sig_value=sig_value,
        pe=sig_owner_pe
    ))
    ctx.gm_state.write_pointer(resolved_addr, sig_value)
    ctx.record_operation(Operation(
        op_type='OP_GM_STORE',
        level='hardware',
        kernel_id=ctx.kernel_id,
        addr=sig_addr_actual,
        sig_addr=sig_addr_actual,
        sig_owner_pe=sig_owner_pe,
        sig_offset=sig_offset,
        value=sig_value,
        pe=sig_owner_pe,
    ))


def signal_add(sig_addr: Union[int, Buffer], sig_value: int, pe: int) -> None:
    """原子加信号

    对应 SHMEM: aclshmemi_signal_add()

    地址语义:
        sig_addr: 信号槽的对称地址模板。
        pe: 信号 owner PE。内部用 `(sig_addr, pe)` 解析目标地址。
    """
    ctx = get_kernel_context()
    sig_addr_actual, sig_owner_pe, resolved_addr, sig_offset = _signal_addr_meta(sig_addr, owner_pe=pe)

    ctx.record_operation(Operation(
        op_type='OP_SIGNAL_ADD',
        level='primitive',
        kernel_id=ctx.kernel_id,
        sig_addr=sig_addr_actual,
        sig_owner_pe=sig_owner_pe,
        sig_offset=sig_offset,
        sig_value=sig_value,
        pe=sig_owner_pe
    ))
    current = ctx.gm_state.read_pointer(resolved_addr)
    updated = current + sig_value
    ctx.record_operation(Operation(
        op_type='OP_GM_LOAD',
        level='hardware',
        kernel_id=ctx.kernel_id,
        addr=sig_addr_actual,
        sig_addr=sig_addr_actual,
        sig_owner_pe=sig_owner_pe,
        sig_offset=sig_offset,
        value=current,
        pe=sig_owner_pe,
    ))
    ctx.gm_state.write_pointer(resolved_addr, updated)
    ctx.record_operation(Operation(
        op_type='OP_GM_STORE',
        level='hardware',
        kernel_id=ctx.kernel_id,
        addr=sig_addr_actual,
        sig_addr=sig_addr_actual,
        sig_owner_pe=sig_owner_pe,
        sig_offset=sig_offset,
        value=updated,
        pe=sig_owner_pe,
    ))


def signal_fetch(sig_addr: Union[int, Buffer], pe: int) -> int:
    """读取信号值

    对应 SHMEM: aclshmemi_signal_fetch()

    地址语义:
        sig_addr: 信号槽的对称地址模板。
        pe: 信号 owner PE。内部用 `(sig_addr, pe)` 解析读取地址。
    """
    ctx = get_kernel_context()
    sig_addr_actual, sig_owner_pe, resolved_addr, sig_offset = _signal_addr_meta(sig_addr, owner_pe=pe)

    ctx.record_operation(Operation(
        op_type='OP_SIGNAL_FETCH',
        level='primitive',
        kernel_id=ctx.kernel_id,
        sig_addr=sig_addr_actual,
        sig_owner_pe=sig_owner_pe,
        sig_offset=sig_offset,
        pe=sig_owner_pe
    ))
    value = ctx.gm_state.read_pointer(resolved_addr)
    ctx.record_operation(Operation(
        op_type='OP_GM_LOAD',
        level='hardware',
        kernel_id=ctx.kernel_id,
        addr=sig_addr_actual,
        sig_addr=sig_addr_actual,
        sig_owner_pe=sig_owner_pe,
        sig_offset=sig_offset,
        value=value,
        pe=sig_owner_pe,
    ))
    return value


def signal_wait_until(
    sig_addr: Union[int, Buffer],
    cmp: str,
    cmp_val: int,
    max_spins: int = 8,
    assume_satisfied: Optional[bool] = None,
    assume_value: Optional[int] = None,
    assume_spins: Optional[int] = None,
    assume_source: str = 'user',
) -> None:
    """等待信号满足条件

    对应 SHMEM: aclshmem_signal_wait_until()

    参数:
        sig_addr: 实际被轮询地址。
            - 本地 wait: 传本地对称地址模板即可。
            - 远端 wait: 先 `peer_ptr(sig_addr, pe)` 再传入。
        cmp: 比较操作 ('EQ', 'NE', 'LT', 'LE', 'GT', 'GE')
        cmp_val: 比较值
        assume_satisfied: 用户显式假设 wait 是否满足
        assume_value: 用户显式假设的读取值
        assume_spins: 用户显式假设轮询次数
        assume_source: 假设来源标识（默认 user）
    """
    ctx = get_kernel_context()
    cmp = validate_cmp(cmp)
    host_ctx = _get_host_context()
    sig_addr_actual, sig_owner_pe, resolved_addr, sig_offset = _signal_addr_meta(sig_addr, owner_pe=None)
    has_assume = any(v is not None for v in (assume_satisfied, assume_value, assume_spins))
    strict_mode = getattr(host_ctx.sim_config, 'wait_assume_strict', False)
    legacy_strict_mode = getattr(host_ctx.hw_config, 'wait_assume_strict', None)
    if legacy_strict_mode is not None:
        strict_mode = bool(legacy_strict_mode)
    if strict_mode and not has_assume:
        raise ValueError("signal_wait_until requires assume_* in strict mode")

    ctx.record_operation(Operation(
        op_type='OP_SIGNAL_WAIT_UNTIL',
        level='primitive',
        kernel_id=ctx.kernel_id,
        sig_addr=sig_addr_actual,
        sig_owner_pe=sig_owner_pe,
        sig_offset=sig_offset,
        cmp=cmp,
        cmp_val=cmp_val,
        max_spins=max_spins,
        assume_satisfied=assume_satisfied,
        assume_value=assume_value,
        assume_spins=assume_spins,
        assume_source=assume_source if has_assume else None,
        wait_kind='wait',
    ))
    if has_assume:
        last_value = cmp_val if assume_value is None else int(assume_value)
        satisfied = _compare(last_value, cmp, cmp_val) if assume_satisfied is None else bool(assume_satisfied)
        if assume_spins is None:
            spins = 1
        else:
            spins = max(1, min(int(assume_spins), max_spins))
    else:
        satisfied = False
        spins = 0
        last_value = 0
        for i in range(max_spins):
            spins = i + 1
            last_value = ctx.gm_state.read_pointer(resolved_addr)
            # NetiDSL trace contract for signal-wait keeps a single L3 check record.
            # Polling is an internal behavior summarized by spins/satisfied.
            if _compare(last_value, cmp, cmp_val):
                satisfied = True
                break

    ctx.record_operation(Operation(
        op_type='OP_SIGNAL_WAIT_CHECK',
        level='hardware',
        kernel_id=ctx.kernel_id,
        sig_addr=sig_addr_actual,
        sig_owner_pe=sig_owner_pe,
        sig_offset=sig_offset,
        cmp=cmp,
        cmp_val=cmp_val,
        spins=spins,
        satisfied=satisfied,
        value=last_value,
        assume_satisfied=assume_satisfied,
        assume_value=assume_value,
        assume_spins=assume_spins,
        assume_source=assume_source if has_assume else None,
        wait_kind='wait',
    ))
