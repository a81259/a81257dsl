"""wait/test 原语。"""

from __future__ import annotations

from netidsl.core.operation import Operation
from netidsl.device.kernel import get_kernel_context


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


def _get_host_context():
    import netidsl as nl
    return nl._host_context


def _resolve_addr(addr: int) -> int:
    ctx = get_kernel_context()
    host_ctx = _get_host_context()
    return host_ctx.address_translator.resolve_for_pe(addr, ctx.rank)


def _poll_once(resolved_addr: int) -> int:
    ctx = get_kernel_context()
    value = ctx.gm_state.read_pointer(resolved_addr)
    ctx.record_operation(Operation(
        op_type='OP_GM_LOAD',
        level='hardware',
        kernel_id=ctx.kernel_id,
        addr=resolved_addr,
        resolved_addr=resolved_addr,
        value=value,
    ))
    ctx.record_operation(Operation(
        op_type='OP_CACHE_LINE_INVALIDATE',
        level='hardware',
        kernel_id=ctx.kernel_id,
        addr=resolved_addr,
        resolved_addr=resolved_addr,
    ))
    return value


def _record_check(op_type: str, addr: int, cmp: str, cmp_val: int, matched: bool) -> None:
    ctx = get_kernel_context()
    ctx.record_operation(Operation(
        op_type=op_type,
        level='hardware',
        kernel_id=ctx.kernel_id,
        addrs=[addr],
        cmp=cmp,
        cmp_val=cmp_val,
        matched=[0] if matched else [],
    ))


def wait_until(addr: int, cmp: str, cmp_val: int) -> None:
    """等待地址值满足比较条件。"""
    ctx = get_kernel_context()
    resolved_addr = _resolve_addr(addr)
    ctx.record_operation(Operation(
        op_type='OP_WAIT_UNTIL',
        level='primitive',
        kernel_id=ctx.kernel_id,
        addr=resolved_addr,
        cmp=cmp,
        cmp_val=cmp_val,
    ))
    matched = _compare(_poll_once(resolved_addr), cmp, cmp_val)
    _record_check('OP_WAIT_UNTIL_CHECK', resolved_addr, cmp, cmp_val, matched)


def test(addr: int, cmp: str, cmp_val: int) -> bool:
    """测试地址值是否满足比较条件。"""
    ctx = get_kernel_context()
    resolved_addr = _resolve_addr(addr)
    ctx.record_operation(Operation(
        op_type='OP_TEST',
        level='primitive',
        kernel_id=ctx.kernel_id,
        addr=resolved_addr,
        cmp=cmp,
        cmp_val=cmp_val,
    ))
    result = _compare(_poll_once(resolved_addr), cmp, cmp_val)
    _record_check('OP_TEST_CHECK', resolved_addr, cmp, cmp_val, result)
    return result
