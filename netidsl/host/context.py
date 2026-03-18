"""Host 端上下文管理"""

from netidsl.core.buffer import Buffer
from netidsl.core.config import HardwareConfig, SimulationConfig
from netidsl.hardware.address import AddressTranslator
from netidsl.host.team import TeamRegistry

ADDR_SHIFT = 40
GLOBAL_PREFIX_BASE = 0x10


class HostContext:
    """Host 端全局上下文"""

    def __init__(self, rank, nranks, heap_base=None, p2p_heap_bases=None, runtime_config=None):
        self.rank = rank
        self.nranks = nranks
        self.buffers = []
        self.kernels = []
        self.runtime_config = runtime_config if isinstance(runtime_config, dict) else {}
        self.hw_config = HardwareConfig(runtime_config=self.runtime_config)
        self.sim_config = SimulationConfig(runtime_config=self.runtime_config)
        self.topology = {}  # {pe: engine}
        self.team_registry = TeamRegistry(nranks)

        host_cfg = {}
        runtime_host = self.runtime_config.get("host", {})
        if isinstance(runtime_host, dict):
            host_cfg.update(runtime_host)
        address_cfg = host_cfg.get("address", {})
        if not isinstance(address_cfg, dict):
            address_cfg = {}
        self.addr_shift = int(address_cfg.get("addr_shift", ADDR_SHIFT))
        self.global_prefix_base = int(address_cfg.get("global_prefix_base", GLOBAL_PREFIX_BASE))

        # 地址空间编码:
        # - 模板地址: 前缀 0x0...
        # - 全局地址: 前缀 0x(0x10 + rank)...
        default_p2p_heap_bases = {
            pe: ((self.global_prefix_base + pe) << self.addr_shift)
            for pe in range(nranks)
        }
        self.p2p_heap_bases = default_p2p_heap_bases if p2p_heap_bases is None else p2p_heap_bases

        # 堆地址管理：未显式指定时默认取本 rank 的基址；显式传 0 必须保留。
        if heap_base is None:
            self.heap_base = self.p2p_heap_bases.get(
                rank,
                (self.global_prefix_base + rank) << self.addr_shift,
            )
        else:
            self.heap_base = heap_base
        self.heap_offset = 0

        # 地址转换器
        self.address_translator = AddressTranslator(self)

        # RDMA 追踪
        self.rdma_pending_pes = set()
        self.rdma_head_counters = {}  # {(pe, qp_idx): head_counter}

        # SDMA 追踪
        self.sdma_pending_pes = set()

        # 异步句柄追踪
        self.async_handles = {}

    def malloc(self, size, name=None):
        """分配对称内存"""
        addr = self.heap_base + self.heap_offset
        buf = Buffer(size, addr=addr, name=name)
        self.heap_offset += size
        self.buffers.append(buf)
        return buf

    def set_topology(self, src_pe, dst_pe, engine):
        """设置 PE 对间的通信引擎

        Args:
            src_pe: 源 PE
            dst_pe: 目标 PE
            engine: 通信引擎 ('MTE', 'SDMA', 'RDMA')
        """
        key = (src_pe, dst_pe)
        self.topology[key] = engine

    def config_hardware(self, **kwargs):
        """配置硬件参数"""
        for k, v in kwargs.items():
            if hasattr(self.hw_config, k):
                setattr(self.hw_config, k, v)

    def config_simulation(self, **kwargs):
        """配置仿真全局参数"""
        for k, v in kwargs.items():
            if hasattr(self.sim_config, k):
                setattr(self.sim_config, k, v)

    def track_rdma_op(self, pe: int, qp_idx: int = 0) -> None:
        """记录 RDMA 操作"""
        self.rdma_pending_pes.add(pe)
        key: tuple = (pe, qp_idx)
        self.rdma_head_counters[key] = self.rdma_head_counters.get(key, 0) + 1

    def get_rdma_head(self, pe: int, qp_idx: int = 0) -> int:
        """获取当前 head 计数"""
        return self.rdma_head_counters.get((pe, qp_idx), 0)

    def track_sdma_op(self, pe: int) -> None:
        """记录 SDMA 操作"""
        self.sdma_pending_pes.add(pe)

    def register_async(self, engine: str, pe: int, qp_idx: int = 0):
        from netidsl.device.async_handle import AsyncHandle

        hid = f"h{len(self.async_handles)}"
        handle = AsyncHandle(handle_id=hid, engine=str(engine).upper(), pe=int(pe), qp_idx=int(qp_idx))
        self.async_handles[hid] = handle
        return handle

    def query_async(self, engine: str = None, pe: int = None):
        matched = []
        engine_filter = str(engine).upper() if engine is not None else None
        pe_filter = int(pe) if pe is not None else None
        for handle in self.async_handles.values():
            if engine_filter is not None and handle.engine != engine_filter:
                continue
            if pe_filter is not None and handle.pe != pe_filter:
                continue
            matched.append(handle)
        return matched

    def consume_async(self, handles=None) -> None:
        if handles is None:
            self.async_handles.clear()
            return
        for handle in handles:
            self.async_handles.pop(handle.handle_id, None)
