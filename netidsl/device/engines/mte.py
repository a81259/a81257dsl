"""MTE 引擎实现"""

from netidsl.hardware.memory_ops import MemoryOps
from netidsl.hardware.events import HardwareEvents


def _pingpong_event_ids(sync_id):
    base = int(sync_id)
    return (base, base + 1)


def _iter_chunk_sizes(size, ub_size):
    if size <= 0 or ub_size <= 0:
        return []
    repeat_times = size // ub_size
    remain = size % ub_size
    chunks = [ub_size] * repeat_times
    if remain > 0:
        chunks.append(remain)
    return chunks


def mte_put(dst_addr, src_addr, size, remote_addr, sync_id, ub_size, pe=None):
    """MTE put：GM → UB → GM（远端）"""
    chunks = _iter_chunk_sizes(size, ub_size)
    if not chunks:
        return

    event_a, event_b = _pingpong_event_ids(sync_id)

    # 对齐 SHMEM CopyGMToGM: 预先置位两个 ping-pong 事件槽位。
    HardwareEvents.set_flag(event_a, HardwareEvents.MTE3_MTE2)
    HardwareEvents.set_flag(event_b, HardwareEvents.MTE3_MTE2)

    for i, chunk_size in enumerate(chunks):
        offset = i * ub_size
        event_id = event_a if (i % 2 == 0) else event_b

        HardwareEvents.wait_flag(event_id, HardwareEvents.MTE3_MTE2)
        MemoryOps.copy_gm2ub('UB', src_addr + offset, chunk_size, pe=pe)
        HardwareEvents.set_flag(event_id, HardwareEvents.MTE2_MTE3)
        HardwareEvents.wait_flag(event_id, HardwareEvents.MTE2_MTE3)
        MemoryOps.copy_ub2gm(remote_addr + offset, 'UB', chunk_size, pe=pe)
        HardwareEvents.set_flag(event_id, HardwareEvents.MTE3_MTE2)

    # 对齐 SHMEM CopyGMToGM: 收尾等待两个事件槽位回到可用状态。
    HardwareEvents.wait_flag(event_a, HardwareEvents.MTE3_MTE2)
    HardwareEvents.wait_flag(event_b, HardwareEvents.MTE3_MTE2)


def mte_get(dst_addr, src_addr, size, remote_addr, sync_id, ub_size, pe=None):
    """MTE get：GM（远端）→ UB → GM"""
    chunks = _iter_chunk_sizes(size, ub_size)
    if not chunks:
        return

    event_a, event_b = _pingpong_event_ids(sync_id)

    # 对齐 SHMEM CopyGMToGM: 预先置位两个 ping-pong 事件槽位。
    HardwareEvents.set_flag(event_a, HardwareEvents.MTE3_MTE2)
    HardwareEvents.set_flag(event_b, HardwareEvents.MTE3_MTE2)

    for i, chunk_size in enumerate(chunks):
        offset = i * ub_size
        event_id = event_a if (i % 2 == 0) else event_b

        HardwareEvents.wait_flag(event_id, HardwareEvents.MTE3_MTE2)
        MemoryOps.copy_gm2ub('UB', remote_addr + offset, chunk_size, pe=pe)
        HardwareEvents.set_flag(event_id, HardwareEvents.MTE2_MTE3)
        HardwareEvents.wait_flag(event_id, HardwareEvents.MTE2_MTE3)
        MemoryOps.copy_ub2gm(dst_addr + offset, 'UB', chunk_size, pe=pe)
        HardwareEvents.set_flag(event_id, HardwareEvents.MTE3_MTE2)

    # 对齐 SHMEM CopyGMToGM: 收尾等待两个事件槽位回到可用状态。
    HardwareEvents.wait_flag(event_a, HardwareEvents.MTE3_MTE2)
    HardwareEvents.wait_flag(event_b, HardwareEvents.MTE3_MTE2)
