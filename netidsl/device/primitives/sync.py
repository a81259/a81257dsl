"""同步原语"""

from netidsl.core.operation import Operation
from netidsl.device.intrinsics import get_aiv_idx, get_aiv_num
from netidsl.device.kernel import get_kernel_context
from netidsl.device.primitives.memory_scalar import cache_line_invalidate, gm_store
from netidsl.device.primitives.signal import signal_wait_until
from netidsl.device.primitives.address import _resolve_team_name, team_pe_mapping
from netidsl.device.validation import validate_pe, validate_size


def barrier_core() -> None:
    """AIV 内屏障同步

    对应 SHMEM: barrier_core()
    所有 AIV 在此点同步
    """
    ctx = get_kernel_context()
    ctx.record_operation(Operation(op_type='OP_BARRIER_CORE', level='primitive', kernel_id=ctx.kernel_id))
    ctx.record_operation(Operation(
        op_type='OP_ASCENDC_SYNCALL',
        level='hardware',
        kernel_id=ctx.kernel_id,
        is_aiv_only=True,
        sync_group='rank_all_aiv',
    ))


def barrier_all() -> None:
    """全局屏障 = barrier_core + 跨 PE 同步

    对应 SHMEM: barrier_all()
    """
    barrier_core()
    # 跨 PE 同步
    ctx = get_kernel_context()
    ctx.record_operation(Operation(op_type='OP_BARRIER', level='primitive', kernel_id=ctx.kernel_id))
    # 参考 shmem barrier: team 内通知 + 等待
    ctx.record_operation(Operation(
        op_type='OP_BARRIER_NOTIFY',
        level='hardware',
        kernel_id=ctx.kernel_id,
        team='WORLD',
    ))
    ctx.record_operation(Operation(
        op_type='OP_BARRIER_WAIT',
        level='hardware',
        kernel_id=ctx.kernel_id,
        team='WORLD',
    ))


def barrier(team=None) -> None:
    """团队屏障（当前以 all 语义建模）。

    Args:
        team: team 标识。当前未实现 team 映射时, None 等价 WORLD。
    """
    ctx = get_kernel_context()
    if team is None:
        barrier_all()
        return
    barrier_core()
    team_name = _resolve_team_name(team)
    team_members = team_pe_mapping(team)
    ctx.record_operation(Operation(
        op_type='OP_BARRIER_TEAM',
        level='primitive',
        kernel_id=ctx.kernel_id,
        team=team_name,
        team_members=team_members,
    ))
    ctx.record_operation(Operation(
        op_type='OP_BARRIER_NOTIFY',
        level='hardware',
        kernel_id=ctx.kernel_id,
        team=team_name,
        team_members=team_members,
    ))
    ctx.record_operation(Operation(
        op_type='OP_BARRIER_WAIT',
        level='hardware',
        kernel_id=ctx.kernel_id,
        team=team_name,
        team_members=team_members,
    ))


def fence():
    """内存栅栏 = pipe_barrier"""
    pipe_barrier()


def pipe_barrier(pipe: str = 'PIPE_ALL', **metadata):
    """管道屏障（本地 AIV 内）"""
    normalized = str(pipe or '').strip().upper()
    if normalized in {'PIPE_S', 'S', 'SCALAR'}:
        # Ascend 约束: PipeBarrier<PIPE_S> 为非法用法。
        raise ValueError("pipe_barrier does not support PIPE_S; use PIPE_ALL or a non-scalar pipe.")
    ctx = get_kernel_context()
    extra = {k: v for k, v in metadata.items() if v is not None}
    op = Operation(
        op_type='OP_PIPE_BARRIER',
        level='hardware',
        kernel_id=ctx.kernel_id,
        pipe=pipe,
        **extra,
    )
    ctx.record_operation(op)


def sync_all(**metadata) -> None:
    """全核同步（SyncAll）。

    语义对应 AscendC::SyncAll<true>()，用于同一 rank 内的核间阶段对齐。
    """
    ctx = get_kernel_context()
    extra = {k: v for k, v in metadata.items() if v is not None}
    ctx.record_operation(Operation(
        op_type='OP_SYNC_ALL',
        level='primitive',
        kernel_id=ctx.kernel_id,
        **extra,
    ))
    ctx.record_operation(Operation(
        op_type='OP_ASCENDC_SYNCALL',
        level='hardware',
        kernel_id=ctx.kernel_id,
        is_aiv_only=True,
        sync_group='rank_all_aiv',
        **extra,
    ))


def sync(team=None) -> None:
    """团队同步（当前以 all 语义建模）。"""
    ctx = get_kernel_context()
    if team is None:
        sync_all()
        return
    team_name = _resolve_team_name(team)
    team_members = team_pe_mapping(team)
    ctx.record_operation(Operation(
        op_type='OP_SYNC_TEAM',
        level='primitive',
        kernel_id=ctx.kernel_id,
        team=team_name,
        team_members=team_members,
    ))
    ctx.record_operation(Operation(
        op_type='OP_ASCENDC_SYNCALL',
        level='hardware',
        kernel_id=ctx.kernel_id,
        is_aiv_only=True,
        sync_group=f"team:{team_name}",
        team=team_name,
        team_members=team_members,
    ))


def cross_core_set_flag(channel: int, value: int, pipe: str = 'MTE3', **metadata) -> None:
    """跨核设置同步标志。

    语义对应 AscendC::CrossCoreSetFlag，使用 channel/value 表达阶段号。
    """
    ctx = get_kernel_context()
    extra = {k: v for k, v in metadata.items() if v is not None}
    ctx.record_operation(Operation(
        op_type='OP_CROSS_CORE_SET_FLAG',
        level='primitive',
        kernel_id=ctx.kernel_id,
        channel=channel,
        value=value,
        pipe=pipe,
        **extra,
    ))
    ctx.record_operation(Operation(
        op_type='OP_ASCENDC_CROSS_CORE_SET_FLAG',
        level='hardware',
        kernel_id=ctx.kernel_id,
        channel=channel,
        value=value,
        pipe=pipe,
        **extra,
    ))


def cross_core_wait_flag(channel: int, value: int, **metadata) -> None:
    """跨核等待同步标志。

    语义对应 AscendC::CrossCoreWaitFlag，用于等待指定阶段完成。
    """
    ctx = get_kernel_context()
    extra = {k: v for k, v in metadata.items() if v is not None}
    ctx.record_operation(Operation(
        op_type='OP_CROSS_CORE_WAIT_FLAG',
        level='primitive',
        kernel_id=ctx.kernel_id,
        channel=channel,
        value=value,
        **extra,
    ))
    ctx.record_operation(Operation(
        op_type='OP_ASCENDC_CROSS_CORE_WAIT_FLAG',
        level='hardware',
        kernel_id=ctx.kernel_id,
        channel=channel,
        value=value,
        **extra,
    ))


def cross_rank_sync(
    symmetric_base: int,
    rank_size: int,
    rank: int,
    count: int,
    *,
    assume_mode: bool = False,
    accept_next: bool = True,
) -> None:
    """SHMEM 风格跨 rank 屏障链。

    行为链:
        gm_store(remote) -> cache_line_invalidate(remote) -> signal_wait_until(local_check)
    """
    ctx = get_kernel_context()
    cmp = "GE" if accept_next else "EQ"
    if int(rank_size) <= 0:
        raise ValueError(f"rank_size must be > 0, got {rank_size}")
    validate_pe(rank, rank_size)
    validate_size(count)

    vec_id = get_aiv_idx()
    vec_size = max(1, get_aiv_num())
    sync_counter_base = symmetric_base
    sync_base = symmetric_base + rank_size * 16

    for peer in range(vec_id, rank_size, vec_size):
        ctx.record_operation(Operation(
            op_type="OP_CROSS_RANK_SYNC",
            level="primitive",
            kernel_id=ctx.kernel_id,
            phase="cross_rank_sync",
            peer=peer,
            rank_size=rank_size,
            rank=rank,
            count=count,
            accept_next=accept_next,
            assume_mode=assume_mode,
        ))

        remote_slot = sync_counter_base + rank * 16
        local_check = sync_counter_base + peer * 16

        gm_store(remote_slot, count, pe=peer)
        cache_line_invalidate(remote_slot, pe=peer)
        if assume_mode:
            signal_wait_until(
                local_check,
                cmp,
                count,
                assume_satisfied=True,
                assume_value=count,
                assume_spins=1,
                assume_source="cross_rank_sync",
            )
        else:
            signal_wait_until(local_check, cmp, count)

    # 对齐 SHMEM: 跨核对齐后更新本 rank 的 barrier 轮次计数。
    sync_all()
    gm_store(sync_base, count, pe=rank)
