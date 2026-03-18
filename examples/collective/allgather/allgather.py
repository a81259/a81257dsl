"""AllGather 集合通信示例（基于当前公开原语组合实现）。"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../.."))

import netidsl as nl

SYNC_FLAG_INTERVAL = 16
UB_DMA_MAX_SIZE = 190 * 1024


def _partition(total_size: int, part_idx: int, part_num: int) -> tuple[int, int]:
    """按分片编号返回 (offset, size)，最后一片处理余数。"""
    if part_num <= 0:
        return 0, 0
    base = total_size // part_num
    offset = part_idx * base
    if part_idx == part_num - 1:
        return offset, total_size - offset
    return offset, base


def allgather(
    runtime,
    input_buf: int,
    output_buf: int,
    symm_buf: int,
    sync_buf: int,
    size: int,
    aiv_num: int = 16,
) -> list:
    """AllGather 实现（对齐 original 路径的核心分工与同步语义）。"""

    @nl.kernel
    def allgather_kernel(input_addr: int, output_addr: int, symm_addr: int, sync_addr: int, data_size: int) -> None:
        aiv_idx = nl.get_aiv_idx()
        aiv_total = nl.get_aiv_num()
        my_rank = nl.my_pe()
        nranks = nl.n_pes()

        core_group_num = aiv_total // 2
        if core_group_num <= 0:
            return

        if aiv_idx < core_group_num:
            # 写入阶段：前半组 AIV 将本地输入切片写入对称区并更新本地 flag。
            offset, write_size = _partition(data_size, aiv_idx, core_group_num)
            remaining = write_size
            copied = 0
            chunk_idx = 0

            while remaining > 0:
                chunk_size = min(remaining, UB_DMA_MAX_SIZE)
                nl.put_nbi(
                    symm_addr + offset + copied,
                    input_addr + offset + copied,
                    chunk_size,
                    pe=my_rank,
                    engine="MTE",
                )
                nl.quiet()

                flag_offset = aiv_idx * SYNC_FLAG_INTERVAL
                nl.signal_set(sync_addr + flag_offset, chunk_idx + 1, my_rank)

                remaining -= chunk_size
                copied += chunk_size
                chunk_idx += 1
        else:
            # 读取阶段：后半组 AIV 采用 x/core_rank_idx 映射读取目标 rank 分片。
            nl.barrier_core()
            core_per_rank = core_group_num // nranks
            if core_per_rank <= 0:
                return

            read_aiv_idx = aiv_idx - core_group_num
            x = read_aiv_idx // core_per_rank
            core_rank_idx = read_aiv_idx % core_per_rank
            if x >= nranks:
                return

            part_offset, part_size = _partition(data_size, core_rank_idx, core_per_rank)
            wait_flag_addr = nl.peer_ptr(sync_addr + core_rank_idx * SYNC_FLAG_INTERVAL, pe=x)

            remaining = part_size
            copied = 0
            chunk_idx = 0
            while remaining > 0:
                chunk_size = min(remaining, UB_DMA_MAX_SIZE)
                # 对应 original 的 signal_wait_then_get：等待远端分片就绪后再拉取。
                nl.signal_wait_until(wait_flag_addr, "GE", chunk_idx + 1)
                nl.get_nbi(
                    output_addr + x * data_size + part_offset + copied,
                    symm_addr + part_offset + copied,
                    chunk_size,
                    pe=x,
                    engine="MTE",
                )
                nl.quiet()

                remaining -= chunk_size
                copied += chunk_size
                chunk_idx += 1

    return runtime.launch_kernel(
        allgather_kernel,
        args=(input_buf, output_buf, symm_buf, sync_buf, size),
        aiv_num=aiv_num,
    )


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="NetiDSL AllGather 示例（SHMEM 风格每 rank 初始化）")
    parser.add_argument("--mode", choices=("all", "single"), default="all", help="运行模式: all=遍历所有 rank, single=只运行单个 rank")
    parser.add_argument("--rank", type=int, default=None, help="单 rank 模式下的 rank/PE 编号")
    parser.add_argument("--nranks", type=int, default=4, help="rank/PE 总数")
    parser.add_argument("--data-size", type=int, default=1024 * 4, help="每个 rank 的输入字节数")
    parser.add_argument("--aiv-num", type=int, default=16, help="kernel 使用的 AIV 数")
    parser.add_argument(
        "--output",
        type=str,
        default="examples/collective/allgather/allgather.pb",
        help="基线输出路径（建议 .pb）",
    )
    parser.add_argument(
        "--per-rank-output",
        action="store_true",
        help="是否额外输出每个 rank 的独立 trace（默认关闭）",
    )
    args = parser.parse_args(argv)
    if args.nranks < 1:
        parser.error(f"--nranks must be >= 1, got nranks={args.nranks}")
    if args.mode == "single" and args.rank is None:
        parser.error("--mode single requires --rank")
    if args.rank is not None and not (0 <= args.rank < args.nranks):
        parser.error(f"--rank must satisfy 0 <= rank < nranks, got rank={args.rank}, nranks={args.nranks}")
    return args


def _resolve_ranks(mode: str, rank: int | None, nranks: int) -> list[int]:
    if mode == "single":
        assert rank is not None
        return [rank]
    return list(range(nranks))


def main() -> None:
    args = _parse_args()
    num_ranks = args.nranks
    data_size = args.data_size

    p2p_heap_bases = {rank: ((0x10 + rank) << 40) for rank in range(num_ranks)}
    ranks = _resolve_ranks(args.mode, args.rank, num_ranks)
    baseline_rank = args.rank if args.mode == "single" else 0
    for rank in ranks:
        rt = nl.create_runtime(
            rank=rank,
            nranks=num_ranks,
            p2p_heap_bases=p2p_heap_bases,
        )
        try:
            input_buf = rt.malloc(data_size, name="input_buf")
            output_buf = rt.malloc(data_size * num_ranks, name="output_buf")
            # 对齐 SHMEM 语义: 每个 PE 各有一份 data_size 对称窗口, 远端通过 pe 访问对应实例。
            symm_buf = rt.malloc(data_size, name="symm_buf")
            sync_buf = rt.malloc(256, name="sync_buf")

            ops = allgather(rt, input_buf, output_buf, symm_buf, sync_buf, data_size, aiv_num=args.aiv_num)
            print(f"✅ rank {rank} AllGather 完成，共 {len(ops)} 个操作")

            # 默认仅输出一份基线 PB, 减少仓库噪音。
            if rank == baseline_rank:
                rt.generate(args.output)
            if args.per_rank_output:
                rt.generate(f"examples/collective/allgather/allgather.rank{rank}.pb")
        finally:
            rt.finalize()


if __name__ == "__main__":
    main()
