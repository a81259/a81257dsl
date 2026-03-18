#!/usr/bin/env python3
"""NetIDSL ProtoBuf 交互式查看器 (REPL)

功能：
- 加载多个 rank 的 trace 文件
- 交互式查询和分析
- 对比不同 rank 的操作
- 过滤和搜索操作
"""

import sys
import cmd
from pathlib import Path
from collections import defaultdict

# 添加 netidsl 到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from netidsl.netidsl_codegen.proto import netidsl_pb2


class TraceREPL(cmd.Cmd):
    """交互式 Trace 查看器"""

    intro = """
╔══════════════════════════════════════════════════════════════════════════════╗
║                    NetIDSL ProtoBuf 交互式查看器                              ║
╚══════════════════════════════════════════════════════════════════════════════╝

输入 'help' 查看可用命令
输入 'load <file>' 加载 trace 文件
输入 'quit' 退出

"""
    prompt = "netidsl> "

    def __init__(self):
        super().__init__()
        self.traces = {}  # rank -> trace
        self.current_rank = None

    def do_load(self, arg):
        """加载 trace 文件

        用法:
          load <file.pb>              - 加载单个文件
          load allgather_rank*.pb     - 加载多个文件（使用通配符）
        """
        if not arg:
            print("错误: 请指定文件名")
            return

        # 支持通配符
        files = list(Path(".").glob(arg))
        if not files:
            print(f"错误: 找不到文件: {arg}")
            return

        for file_path in files:
            try:
                with open(file_path, 'rb') as f:
                    trace = netidsl_pb2.CommunicationTrace()
                    trace.ParseFromString(f.read())

                # 检查文件中包含哪些 rank
                ranks_in_file = set(op.rank for op in trace.operations)

                if len(ranks_in_file) == 1:
                    # 单 rank 文件
                    rank = list(ranks_in_file)[0]
                    self.traces[rank] = trace
                    print(f"✓ 加载 rank {rank}: {file_path} ({len(trace.operations)} 个操作)")
                    if self.current_rank is None:
                        self.current_rank = rank
                else:
                    # 多 rank 文件 - 按 rank 分组
                    for rank in sorted(ranks_in_file):
                        # 创建只包含该 rank 操作的 trace
                        rank_trace = netidsl_pb2.CommunicationTrace()
                        rank_trace.CopyFrom(trace)
                        rank_trace.operations.clear()

                        # 只保留该 rank 的操作
                        for op in trace.operations:
                            if op.rank == rank:
                                rank_trace.operations.append(op)

                        self.traces[rank] = rank_trace
                        print(f"✓ 加载 rank {rank}: {file_path} ({len(rank_trace.operations)} 个操作)")

                        if self.current_rank is None:
                            self.current_rank = rank
            except Exception as e:
                print(f"✗ 加载失败 {file_path}: {e}")

        if self.traces:
            print(f"\n当前 rank: {self.current_rank}")
            print(f"已加载 {len(self.traces)} 个 rank")

    def do_ranks(self, arg):
        """显示已加载的所有 rank"""
        if not self.traces:
            print("未加载任何 trace 文件")
            return

        print(f"\n已加载的 rank ({len(self.traces)}):")
        for rank in sorted(self.traces.keys()):
            trace = self.traces[rank]
            marker = "→" if rank == self.current_rank else " "
            print(f"  {marker} Rank {rank}: {len(trace.operations)} 个操作")

    def do_switch(self, arg):
        """切换到指定的 rank

        用法: switch <rank>
        """
        try:
            rank = int(arg)
            if rank not in self.traces:
                print(f"错误: rank {rank} 未加载")
                return
            self.current_rank = rank
            print(f"切换到 rank {rank}")
        except ValueError:
            print("错误: 请输入有效的 rank 编号")

    def do_info(self, arg):
        """显示当前 rank 的基本信息"""
        if not self._check_loaded():
            return

        trace = self.traces[self.current_rank]
        print(f"\n╔═══ Rank {self.current_rank} 信息 ═══")
        print(f"  版本: {trace.version}")
        print(f"  时间戳: {trace.timestamp}")
        print(f"  总 PE 数: {trace.config.nranks}")
        print(f"  并行核心数: {trace.config.block_dim}")
        print(f"  内存区域: {len(trace.config.memory_regions)}")
        print(f"  操作数量: {len(trace.operations)}")

    def do_mem(self, arg):
        """显示内存区域

        用法: mem [rank]
        """
        rank = self._parse_rank_arg(arg)
        if rank is None:
            return

        trace = self.traces[rank]
        print(f"\n💾 Rank {rank} 内存区域 ({len(trace.config.memory_regions)}):")
        for r in trace.config.memory_regions:
            mem_type = netidsl_pb2.MemoryType.Name(r.mem_type)
            end_addr = r.base_addr + r.size
            print(f"  • {r.symbol:15s} 0x{r.base_addr:08x} - 0x{end_addr:08x}  "
                  f"size={r.size:6d}  type={mem_type}")

    def do_ops(self, arg):
        """显示操作列表

        用法:
          ops              - 显示当前 rank 的所有操作
          ops <rank>       - 显示指定 rank 的操作
          ops <start>-<end> - 显示指定范围的操作
        """
        rank = self.current_rank
        start, end = 0, None

        # 解析参数
        if arg:
            if '-' in arg and not arg.startswith('-'):
                # 范围查询: ops 0-10
                parts = arg.split('-')
                try:
                    start = int(parts[0])
                    end = int(parts[1])
                except ValueError:
                    print("错误: 无效的范围格式")
                    return
            else:
                # rank 查询: ops 1
                try:
                    rank = int(arg)
                    if rank not in self.traces:
                        print(f"错误: rank {rank} 未加载")
                        return
                except ValueError:
                    print("错误: 无效的参数")
                    return

        if not self._check_loaded():
            return

        trace = self.traces[rank]
        ops = trace.operations[start:end]

        print(f"\n🔄 Rank {rank} 操作 ({len(ops)} 个):")
        for i, op in enumerate(ops, start=start):
            op_type = netidsl_pb2.OpType.Name(op.type)
            print(f"  [{i:3d}] {op_type:20s} seq={op.sequence}  core={op.block_idx if op.block_idx >= 0 else 0}")

    def do_show(self, arg):
        """显示操作的详细信息

        用法: show <op_index> [rank]
        """
        if not arg:
            print("错误: 请指定操作索引")
            return

        parts = arg.split()
        try:
            op_index = int(parts[0])
            rank = int(parts[1]) if len(parts) > 1 else self.current_rank
        except ValueError:
            print("错误: 无效的参数")
            return

        if rank not in self.traces:
            print(f"错误: rank {rank} 未加载")
            return

        trace = self.traces[rank]
        if op_index >= len(trace.operations):
            print(f"错误: 操作索引超出范围 (最大: {len(trace.operations)-1})")
            return

        op = trace.operations[op_index]
        self._print_operation_detail(op, op_index, rank)

    def do_compare(self, arg):
        """对比不同 rank 的相同操作

        用法: compare <op_index>
        """
        if not arg:
            print("错误: 请指定操作索引")
            return

        try:
            op_index = int(arg)
        except ValueError:
            print("错误: 无效的操作索引")
            return

        if not self.traces:
            print("错误: 未加载任何 trace")
            return

        print(f"\n对比操作 [{op_index}]:")
        print("=" * 80)

        for rank in sorted(self.traces.keys()):
            trace = self.traces[rank]
            if op_index >= len(trace.operations):
                print(f"\nRank {rank}: 操作索引超出范围")
                continue

            op = trace.operations[op_index]
            op_type = netidsl_pb2.OpType.Name(op.type)
            print(f"\n╔═══ Rank {rank} ═══")
            print(f"  类型: {op_type}")

            if op.HasField("src"):
                src_start = op.src.base_addr + op.src.offset
                src_end = src_start + op.size if op.size > 0 else src_start
                print(f"  src: {op.src.symbol}+{op.src.offset} [0x{src_start:08x} - 0x{src_end:08x}]")

            if op.HasField("dst"):
                dst_start = op.dst.base_addr + op.dst.offset
                dst_end = dst_start + op.size if op.size > 0 else dst_start
                print(f"  dst: {op.dst.symbol}+{op.dst.offset} [0x{dst_start:08x} - 0x{dst_end:08x}]")

            if op.size > 0:
                print(f"  size: {op.size} bytes")

            if op.target_pe >= 0:
                print(f"  target_pe: {op.target_pe}")

    def do_filter(self, arg):
        """过滤操作

        用法:
          filter type <op_type>     - 按操作类型过滤
          filter pe <target_pe>     - 按目标 PE 过滤
          filter sync               - 只显示同步操作
        """
        if not arg:
            print("错误: 请指定过滤条件")
            return

        if not self._check_loaded():
            return

        parts = arg.split()
        filter_type = parts[0]
        trace = self.traces[self.current_rank]

        if filter_type == "type" and len(parts) > 1:
            op_type_name = parts[1].upper()
            if not op_type_name.startswith("OP_"):
                op_type_name = "OP_" + op_type_name

            print(f"\n过滤: 类型 = {op_type_name}")
            for i, op in enumerate(trace.operations):
                if netidsl_pb2.OpType.Name(op.type) == op_type_name:
                    print(f"  [{i:3d}] {op_type_name}")

        elif filter_type == "pe" and len(parts) > 1:
            target_pe = int(parts[1])
            print(f"\n过滤: target_pe = {target_pe}")
            for i, op in enumerate(trace.operations):
                if op.target_pe == target_pe:
                    op_type = netidsl_pb2.OpType.Name(op.type)
                    print(f"  [{i:3d}] {op_type:20s} target_pe={target_pe}")

        elif filter_type == "sync":
            print(f"\n过滤: 同步操作")
            sync_types = ["OP_BARRIER", "OP_QUIET", "OP_FENCE", "OP_CORE_BARRIER", "OP_BARRIER_ALL_VEC"]
            for i, op in enumerate(trace.operations):
                op_type = netidsl_pb2.OpType.Name(op.type)
                if op_type in sync_types:
                    print(f"  [{i:3d}] {op_type}")

        else:
            print("错误: 无效的过滤条件")

    def do_stats(self, arg):
        """显示统计信息"""
        if not self._check_loaded():
            return

        trace = self.traces[self.current_rank]

        # 统计操作类型
        op_counts = defaultdict(int)
        for op in trace.operations:
            op_type = netidsl_pb2.OpType.Name(op.type)
            op_counts[op_type] += 1

        print(f"\n📊 Rank {self.current_rank} 统计信息:")
        print(f"\n操作类型分布:")
        for op_type in sorted(op_counts.keys()):
            count = op_counts[op_type]
            percentage = count / len(trace.operations) * 100
            print(f"  {op_type:20s} {count:4d} ({percentage:5.1f}%)")

        # 统计同步点
        sync_types = ["OP_BARRIER", "OP_QUIET", "OP_FENCE", "OP_CORE_BARRIER", "OP_BARRIER_ALL_VEC"]
        sync_count = sum(op_counts[t] for t in sync_types if t in op_counts)
        print(f"\n同步操作: {sync_count}")

    def do_quit(self, arg):
        """退出程序"""
        print("再见！")
        return True

    def do_exit(self, arg):
        """退出程序"""
        return self.do_quit(arg)

    def do_EOF(self, arg):
        """处理 Ctrl+D"""
        print()
        return self.do_quit(arg)

    # 辅助方法

    def _check_loaded(self):
        """检查是否已加载 trace"""
        if not self.traces:
            print("错误: 未加载任何 trace 文件")
            print("使用 'load <file>' 加载文件")
            return False
        if self.current_rank is None:
            print("错误: 未选择 rank")
            return False
        return True

    def _parse_rank_arg(self, arg):
        """解析 rank 参数"""
        if arg:
            try:
                rank = int(arg)
                if rank not in self.traces:
                    print(f"错误: rank {rank} 未加载")
                    return None
                return rank
            except ValueError:
                print("错误: 无效的 rank")
                return None
        else:
            if not self._check_loaded():
                return None
            return self.current_rank

    def _print_operation_detail(self, op, index, rank):
        """打印操作的详细信息"""
        op_type = netidsl_pb2.OpType.Name(op.type)

        print(f"\n╔═══ Rank {rank} 操作 [{index}] ═══")
        print(f"  类型: {op_type}")
        print(f"  序列号: {op.sequence}")
        print(f"  核心: {op.block_idx if op.block_idx >= 0 else 0}")

        if op.HasField("src"):
            src_start = op.src.base_addr + op.src.offset
            src_end = src_start + op.size if op.size > 0 else src_start
            print(f"  源地址: {op.src.symbol}+{op.src.offset}")
            print(f"          [0x{src_start:08x} - 0x{src_end:08x}]")

        if op.HasField("dst"):
            dst_start = op.dst.base_addr + op.dst.offset
            dst_end = dst_start + op.size if op.size > 0 else dst_start
            print(f"  目标地址: {op.dst.symbol}+{op.dst.offset}")
            print(f"            [0x{dst_start:08x} - 0x{dst_end:08x}]")

        if op.size > 0:
            print(f"  大小: {op.size} bytes")

        if op.target_pe >= 0:
            print(f"  目标 PE: {op.target_pe}")

        if op.engine != netidsl_pb2.ENGINE_AUTO:
            engine = netidsl_pb2.HardwareEngine.Name(op.engine)
            print(f"  硬件引擎: {engine}")

        if op.signal_addr > 0:
            print(f"  信号地址: 0x{op.signal_addr:08x}")
            print(f"  信号值: {op.signal_value}")


def main():
    """主函数"""
    repl = TraceREPL()

    # 如果命令行提供了文件，自动加载
    if len(sys.argv) > 1:
        files = " ".join(sys.argv[1:])
        repl.onecmd(f"load {files}")

    repl.cmdloop()


if __name__ == "__main__":
    main()
