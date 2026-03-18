#!/usr/bin/env python3
"""NetIDSL ProtoBuf 可视化工具 - 增强版

改进：
1. 显示内存区域的完整地址范围 (0x{base} - 0x{end})
2. 显示并行信息 (block_idx, 可并行的操作)
3. 分析操作依赖关系
"""

import sys
from pathlib import Path
from collections import defaultdict

# 添加 netidsl 到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from netidsl.netidsl_codegen.proto import netidsl_pb2


def visualize_pb(pb_file: str):
    """可视化 ProtoBuf 文件"""
    with open(pb_file, 'rb') as f:
        trace = netidsl_pb2.CommunicationTrace()
        trace.ParseFromString(f.read())

    print("=" * 80)
    print(f"NetIDSL Communication Trace: {pb_file}")
    print("=" * 80)

    # 元数据
    print(f"\n📋 Metadata")
    print(f"  Version: {trace.version}")
    print(f"  Timestamp: {trace.timestamp}")
    print(f"  Nranks: {trace.config.nranks}")
    print(f"  Block_dim: {trace.config.block_dim} (并行核心数)")

    # 内存区域 - 改进：显示完整地址范围
    print(f"\n💾 Memory Regions ({len(trace.config.memory_regions)})")
    for r in trace.config.memory_regions:
        mem_type = netidsl_pb2.MemoryType.Name(r.mem_type)
        end_addr = r.base_addr + r.size
        print(f"  • {r.symbol:15s} 0x{r.base_addr:08x} - 0x{end_addr:08x}  "
              f"size={r.size:6d}  type={mem_type}")

    # 分析并行性
    print(f"\n🔀 Parallelism Analysis")
    print(f"  Total cores: {trace.config.block_dim}")

    # 统计每个 block_idx 的操作数
    ops_per_block = defaultdict(list)
    for i, op in enumerate(trace.operations):
        block_idx = op.block_idx if op.block_idx >= 0 else 0
        ops_per_block[block_idx].append(i)

    if len(ops_per_block) > 1:
        print(f"  Operations distributed across {len(ops_per_block)} cores:")
        for block_idx in sorted(ops_per_block.keys()):
            op_indices = ops_per_block[block_idx]
            print(f"    Core {block_idx}: {len(op_indices)} operations (indices: {op_indices[:5]}{'...' if len(op_indices) > 5 else ''})")
    else:
        print(f"  All operations on single core (sequential execution)")

    # 分析依赖关系
    print(f"\n🔗 Dependency Analysis")
    analyze_dependencies(trace)

    # 操作序列 - 改进：显示并行信息
    print(f"\n🔄 Operations ({len(trace.operations)})")

    # 按 block_idx 分组显示
    for block_idx in sorted(ops_per_block.keys()):
        if len(ops_per_block) > 1:
            print(f"\n  ╔═══ Core {block_idx} ═══")

        for i in ops_per_block[block_idx]:
            op = trace.operations[i]
            op_type = netidsl_pb2.OpType.Name(op.type)

            # 显示操作头部
            parallel_info = f"core={op.block_idx}" if op.block_idx >= 0 else "core=0"
            print(f"\n  [{i:3d}] {op_type:20s} rank={op.rank}  seq={op.sequence}  {parallel_info}")

            # 显示源地址（带完整范围）
            if op.HasField("src"):
                src_start = op.src.base_addr + op.src.offset
                src_end = src_start + op.size if op.size > 0 else src_start
                print(f"       src: {op.src.symbol}+{op.src.offset} "
                      f"[0x{src_start:08x} - 0x{src_end:08x}]")

            # 显示目标地址（带完整范围）
            if op.HasField("dst"):
                dst_start = op.dst.base_addr + op.dst.offset
                dst_end = dst_start + op.size if op.size > 0 else dst_start
                print(f"       dst: {op.dst.symbol}+{op.dst.offset} "
                      f"[0x{dst_start:08x} - 0x{dst_end:08x}]")

            if op.size > 0:
                print(f"       size: {op.size} bytes")

            if op.target_pe >= 0:
                print(f"       target_pe: {op.target_pe}")

            if op.engine != netidsl_pb2.ENGINE_AUTO:
                engine = netidsl_pb2.HardwareEngine.Name(op.engine)
                print(f"       engine: {engine}")

            if op.signal_addr > 0:
                print(f"       signal_addr: 0x{op.signal_addr:08x}")
                print(f"       signal_value: {op.signal_value}")

            # 显示集合通信信息
            if op.HasField("perf_hints"):
                hints = op.perf_hints
                if hints.use_double_buffer:
                    print(f"       perf: double_buffer=True, chunk_size={hints.chunk_size}, "
                          f"pipeline_stages={hints.pipeline_stages}")

    print("\n" + "=" * 80)


def analyze_dependencies(trace):
    """分析操作之间的依赖关系"""

    # 分析同步点
    sync_ops = []
    for i, op in enumerate(trace.operations):
        op_type = netidsl_pb2.OpType.Name(op.type)
        if op_type in ["OP_BARRIER", "OP_QUIET", "OP_FENCE", "OP_CORE_BARRIER", "OP_BARRIER_ALL_VEC"]:
            sync_ops.append((i, op_type))

    if sync_ops:
        print(f"  Synchronization points: {len(sync_ops)}")
        for i, op_type in sync_ops[:5]:  # 只显示前 5 个
            print(f"    [{i:3d}] {op_type}")
        if len(sync_ops) > 5:
            print(f"    ... and {len(sync_ops) - 5} more")
    else:
        print(f"  No explicit synchronization points")

    # 分析信号依赖
    signal_producers = {}  # signal_addr -> [op_indices]
    signal_consumers = {}  # signal_addr -> [op_indices]

    for i, op in enumerate(trace.operations):
        op_type = netidsl_pb2.OpType.Name(op.type)
        if op_type in ["OP_SIGNAL_OP", "OP_PUT_SIGNAL"]:
            if op.signal_addr not in signal_producers:
                signal_producers[op.signal_addr] = []
            signal_producers[op.signal_addr].append(i)
        elif op_type == "OP_SIGNAL_WAIT":
            if op.signal_addr not in signal_consumers:
                signal_consumers[op.signal_addr] = []
            signal_consumers[op.signal_addr].append(i)

    if signal_producers:
        print(f"\n  Signal dependencies: {len(signal_producers)} signal addresses")
        for signal_addr in sorted(signal_producers.keys())[:3]:  # 只显示前 3 个
            producers = signal_producers[signal_addr]
            consumers = signal_consumers.get(signal_addr, [])
            print(f"    Signal 0x{signal_addr:08x}: {len(producers)} producers → {len(consumers)} consumers")
        if len(signal_producers) > 3:
            print(f"    ... and {len(signal_producers) - 3} more signals")

    # 分析可并行的操作段
    print(f"\n  Parallelizable segments:")
    analyze_parallelizable_segments(trace)


def analyze_parallelizable_segments(trace):
    """分析可并行执行的操作段"""

    segments = []
    current_segment = []

    for i, op in enumerate(trace.operations):
        op_type = netidsl_pb2.OpType.Name(op.type)

        # 遇到同步点，结束当前段
        if op_type in ["OP_BARRIER", "OP_QUIET", "OP_FENCE", "OP_CORE_BARRIER", "OP_BARRIER_ALL_VEC"]:
            if current_segment:
                segments.append(current_segment)
                current_segment = []
            segments.append([i])  # 同步点单独成段
        else:
            current_segment.append(i)

    if current_segment:
        segments.append(current_segment)

    # 显示可并行段
    parallel_segments = [seg for seg in segments if len(seg) > 1]
    if parallel_segments:
        print(f"    Found {len(parallel_segments)} parallelizable segments:")
        for seg_idx, seg in enumerate(parallel_segments[:3]):  # 只显示前 3 个
            print(f"      Segment {seg_idx}: ops [{seg[0]}-{seg[-1]}] ({len(seg)} operations)")
        if len(parallel_segments) > 3:
            print(f"      ... and {len(parallel_segments) - 3} more segments")
    else:
        print(f"    No parallelizable segments (all operations are sequential)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python visualize_pb.py <file.pb>")
        sys.exit(1)

    pb_file = sys.argv[1]
    if not Path(pb_file).exists():
        print(f"Error: File not found: {pb_file}")
        sys.exit(1)

    visualize_pb(pb_file)
