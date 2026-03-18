import warnings
from typing import Any, Dict, List

from netidsl.host.context import HostContext
from netidsl.host.runtime import RankRuntime, create_runtime
from netidsl.core.config_loader import load_config
from netidsl.device.kernel import kernel, KernelExecutor
from netidsl.device.intrinsics import get_aiv_idx, get_aiv_num, my_pe, n_pes
from netidsl.device.primitives.rma import (
    put, get, put_nbi, get_nbi, putmem_signal, putmem_signal_nbi, quiet,
    sdma_put_nbi, sdma_get_nbi, sdma_quiet,
    roce_put_nbi, roce_get_nbi, handle_wait,
)
from netidsl.device.primitives.sync import (
    barrier_core, barrier_all, barrier,
    fence, pipe_barrier, sync_all, sync, cross_core_set_flag, cross_core_wait_flag, cross_rank_sync
)
from netidsl.device.primitives.signal import signal_set, signal_add, signal_fetch, signal_wait_until
from netidsl.device.primitives.wait_test import (
    wait_until, test,
)
from netidsl.device.primitives.address import (
    peer_ptr, team_my_pe, team_n_pes, team_translate_pe, team_pe_mapping
)
from netidsl.device.primitives.memory_scalar import (
    gm_store, gm_load, cache_line_invalidate,
    int_p, int_g, long_p, long_g, float_p, float_g,
)
from netidsl.device.primitives.compute_trace import compute_stage

_host_context = None


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _load_legacy_runtime_config(config_path: str, entry: str) -> Dict[str, Any]:
    warnings.warn(
        f"{entry}(config_path=...) is deprecated and will be removed in a future release. "
        "Please configure hardware/simulation/topology in Python examples directly.",
        DeprecationWarning,
        stacklevel=3,
    )
    cfg = load_config(config_path)
    if not isinstance(cfg, dict):
        raise ValueError("legacy config root must be a table/map")
    return cfg


def _split_output_path(output_path: str):
    """仅识别受支持的输出扩展名, 避免误裁剪 `allgather.rank0` 这类前缀。"""
    for ext in ('.pb', '.csv', '.json', '.html'):
        if output_path.endswith(ext):
            return output_path[:-len(ext)], ext
    return output_path, ''

def init(
    rank: int,
    nranks: int,
    heap_base=None,
    p2p_heap_bases=None,
    config_path: str = None,
    simulate_all_ranks: bool = False,
) -> None:
    """初始化 Neti-DSL

    Args:
        rank: 当前 PE 编号
        nranks: PE 总数
        heap_base: 本地堆基址（可选，默认按规律分布）
        p2p_heap_bases: 所有 PE 的堆基址映射（可选，默认按规律分布）
        config_path: 已弃用。硬件/仿真参数请在 Python 用例中显式调用配置 API。
        simulate_all_ranks: 是否在一次 launch 中自动模拟全部 rank（默认 False）。
    """
    global _host_context
    if nranks <= 0:
        raise ValueError("nranks must be > 0")
    if rank < 0 or rank >= nranks:
        raise ValueError(f"rank must satisfy 0 <= rank < nranks, got rank={rank}, nranks={nranks}")
    runtime_config: Dict[str, Any] = {}
    if config_path:
        runtime_config = _load_legacy_runtime_config(config_path, "init")
    simulation_cfg = runtime_config.get("simulation")
    if not isinstance(simulation_cfg, dict):
        simulation_cfg = {}
    if simulate_all_ranks:
        simulation_cfg["multi_rank_simulation"] = True
    else:
        simulation_cfg.setdefault("multi_rank_simulation", False)
    runtime_config["simulation"] = simulation_cfg
    _host_context = HostContext(
        rank,
        nranks,
        heap_base,
        p2p_heap_bases,
        runtime_config=runtime_config,
    )

def malloc(size: int, name: str = None):
    """分配对称内存

    Args:
        size: 字节大小
        name: 可选的缓冲命名，用于 memory map / 可视化展示
    """
    global _host_context
    return _host_context.malloc(size, name=name)


def create_team(name: str, members):
    """创建 team 并返回句柄。"""
    global _host_context
    return _host_context.team_registry.create(name, members)

def set_topology(src_pe: int, dst_pe: int, engine: str):
    """设置 PE 对间的通信引擎

    Args:
        src_pe: 源 PE
        dst_pe: 目标 PE
        engine: 通信引擎 ('MTE', 'SDMA', 'RDMA')
    """
    global _host_context
    _host_context.set_topology(src_pe, dst_pe, engine)

def config_hardware(**kwargs):
    """配置硬件参数

    Args:
        gm_size: GM 大小 (字节)
        ub_size: UB 大小 (字节)
        aiv_num: AIV 数量
        ub_dma_max_size: MTE 最大分块大小 (字节)
    """
    global _host_context
    for k, v in kwargs.items():
        if k == 'gm_size':
            _host_context.hw_config.set_gm_size(v)
        elif k == 'ub_size':
            _host_context.hw_config.set_ub_size(v)
        elif k == 'aiv_num':
            _host_context.hw_config.set_aiv_num(v)
        elif k == 'ub_dma_max_size':
            _host_context.hw_config.set_ub_dma_max_size(v)
        elif k in {'multi_rank_simulation', 'wait_assume_strict'}:
            # 兼容旧调用方式：仿真全局参数已迁移到 simulation 配置域。
            setattr(_host_context.sim_config, k, bool(v))
        elif hasattr(_host_context.hw_config, k):
            setattr(_host_context.hw_config, k, v)
        else:
            raise ValueError(f"Unknown hardware config key: {k}")


def config_simulation(**kwargs):
    """配置仿真全局参数

    Args:
        multi_rank_simulation: 是否启用多 rank 仿真 (默认 False)
        wait_assume_strict: wait/check 是否强制要求 assume (默认 False)
    """
    global _host_context
    _host_context.config_simulation(**kwargs)


def load_config_file(config_path: str):
    """已弃用：运行时配置入口统一为 Python 用例。"""
    global _host_context
    loaded = _load_legacy_runtime_config(config_path, "load_config_file")
    if _host_context is None:
        return loaded

    _host_context.runtime_config = _deep_merge(_host_context.runtime_config, loaded)

    hardware_cfg = loaded.get("hardware")
    if isinstance(hardware_cfg, dict):
        for key, value in hardware_cfg.items():
            if hasattr(_host_context.hw_config, key):
                setattr(_host_context.hw_config, key, value)

    simulation_cfg = loaded.get("simulation")
    if isinstance(simulation_cfg, dict):
        for key, value in simulation_cfg.items():
            if hasattr(_host_context.sim_config, key):
                setattr(_host_context.sim_config, key, value)
    return loaded

def launch_kernel(kernel_func, args, aiv_num=1, stream=None):
    """提交 Kernel 执行"""
    global _host_context
    executor = KernelExecutor(kernel_func, args, aiv_num, _host_context)
    operations = executor.execute()
    _host_context.kernels.append(operations)
    return operations

def finalize() -> None:
    """清理资源"""
    global _host_context
    _host_context = None

def generate(output_path: str) -> None:
    """统一输出入口：先生成 PB，再由 PB 转换可读格式。"""
    global _host_context
    if not _host_context or not _host_context.kernels:
        return

    from netidsl.codegen.pb_serializer import serialize_trace

    # 合并所有 kernel 的操作
    all_operations: List = []
    for kernel_ops in _host_context.kernels:
        all_operations.extend(kernel_ops)

    # 先生成 protobuf
    base, ext = _split_output_path(output_path)
    pb_path = output_path if ext == '.pb' else f"{base}.pb"

    serialize_trace(all_operations, _host_context, pb_path)

    # 可读输出必须由 PB 反序列化后生成，避免多条输出路径造成不一致
    _generate_readable_from_pb(pb_path, output_path)


def _generate_readable_from_pb(pb_path: str, output_path: str) -> None:
    """从 PB 统一转换为可读格式。"""
    base, ext = _split_output_path(output_path)
    if ext == '.pb':
        return

    from netidsl.codegen.trace_generator import TraceGenerator
    from netidsl.codegen.pb_serializer import deserialize_trace

    operations, _ = deserialize_trace(pb_path)
    generator = TraceGenerator(operations, _host_context)

    if ext == '.csv':
        # 默认 CSV 视图使用 primitive 粒度，避免 L1/L2/L3 混杂影响可读性
        generator.generate_csv(output_path, granularity='primitive')
    elif ext == '.json':
        generator.generate_json(output_path)
    elif ext == '.html':
        generator.generate_html(output_path)
    else:
        generator.generate_csv(f"{base}.csv", granularity='primitive')
        generator.generate_csv(f"{base}.kernel.csv", granularity='kernel')
        generator.generate_csv(f"{base}.primitive.csv", granularity='primitive')
        generator.generate_csv(f"{base}.hardware.csv", granularity='hardware')
        generator.generate_json(f"{base}.json")
        generator.generate_html(f"{base}.html")

__all__ = [
    'init', 'finalize', 'malloc', 'create_team', 'set_topology', 'config_hardware', 'config_simulation',
    'launch_kernel', 'generate',
    'RankRuntime', 'create_runtime',
    'kernel', 'get_aiv_idx', 'get_aiv_num', 'my_pe', 'n_pes',
    'put', 'get', 'put_nbi', 'get_nbi', 'putmem_signal', 'putmem_signal_nbi', 'quiet',
    'sdma_put_nbi', 'sdma_get_nbi', 'sdma_quiet',
    'roce_put_nbi', 'roce_get_nbi', 'handle_wait',
    'barrier_core', 'barrier_all', 'barrier',
    'fence', 'pipe_barrier', 'sync_all', 'sync',
    'signal_set', 'signal_add', 'signal_fetch', 'signal_wait_until',
    'wait_until', 'test',
    'peer_ptr', 'team_my_pe', 'team_n_pes', 'team_translate_pe', 'team_pe_mapping',
    'gm_store', 'gm_load', 'cache_line_invalidate',
    'int_p', 'int_g', 'long_p', 'long_g', 'float_p', 'float_g',
    'cross_rank_sync',
    'compute_stage',
]
