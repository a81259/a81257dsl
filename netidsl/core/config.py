"""硬件配置类"""


class HardwareConfig:
    """NPU 硬件配置"""

    def __init__(self, runtime_config=None):
        cfg = {}
        if isinstance(runtime_config, dict):
            runtime_hw = runtime_config.get("hardware", {})
            if isinstance(runtime_hw, dict):
                cfg.update(runtime_hw)

        # 内存配置
        self.gm_size = int(cfg.get("gm_size", 32 * 1024 * 1024 * 1024))  # 默认 32GB
        self.ub_size = int(cfg.get("ub_size", 256 * 1024))  # 默认 256KB

        # AIV 配置
        self.aiv_per_core = int(cfg.get("aiv_per_core", 2))
        self.aiv_num = int(cfg.get("aiv_num", 16))  # 总 AIV 数量

        # 传输配置
        self.ub_dma_max_size = int(cfg.get("ub_dma_max_size", 190 * 1024))  # MTE 最大分块大小

    def set_gm_size(self, size: int):
        """设置 GM 大小"""
        self.gm_size = size

    def set_ub_size(self, size: int):
        """设置 UB 大小"""
        self.ub_size = size

    def set_aiv_num(self, num: int):
        """设置 AIV 数量"""
        self.aiv_num = num

    def set_ub_dma_max_size(self, size: int):
        """设置 MTE 最大分块大小"""
        self.ub_dma_max_size = size


class SimulationConfig:
    """仿真全局配置"""

    def __init__(self, runtime_config=None):
        cfg = {}
        if isinstance(runtime_config, dict):
            runtime_sim = runtime_config.get("simulation", {})
            if isinstance(runtime_sim, dict):
                cfg.update(runtime_sim)

        # 默认与 SHMEM 使用习惯对齐: 每次仅模拟当前 rank，由用户自行控制多进程/多次运行。
        self.multi_rank_simulation = bool(cfg.get("multi_rank_simulation", False))
        self.wait_assume_strict = bool(cfg.get("wait_assume_strict", False))

    def set_multi_rank_simulation(self, enabled: bool):
        self.multi_rank_simulation = bool(enabled)

    def set_wait_assume_strict(self, enabled: bool):
        self.wait_assume_strict = bool(enabled)
