"""硬件事件同步"""

from netidsl.core.operation import Operation


class HardwareEvents:
    """硬件事件（SetFlag/WaitFlag）

    事件类型说明：
    - MTE2_MTE3/MTE3_MTE2: 数据搬移引擎间同步（需要仿真）
    - MTE3_S/V_MTE2/MTE2_V: 计算引擎与数据搬移同步（仅记录，不仿真）
    """

    # 核心事件（数据搬移，需要仿真）
    MTE2_MTE3 = 'MTE2_MTE3'  # MTE2 完成，MTE3 可开始
    MTE3_MTE2 = 'MTE3_MTE2'  # MTE3 完成，MTE2 可开始

    # 扩展事件（计算引擎，仅记录）
    MTE3_S = 'MTE3_S'        # MTE3 → Scalar（集合通信）
    V_MTE2 = 'V_MTE2'        # Vector → MTE2（计算完成）
    MTE2_V = 'MTE2_V'        # MTE2 → Vector（数据就绪）

    @staticmethod
    def set_flag(event_id: int, event_type: str, **metadata) -> None:
        """设置硬件事件"""
        from netidsl.device.kernel import get_kernel_context
        ctx = get_kernel_context()
        extra = {k: v for k, v in metadata.items() if v is not None}
        ctx.record_operation(Operation(
            'OP_SET_FLAG',
            level='hardware',
            kernel_id=ctx.kernel_id,
            event_id=event_id,
            event_type=event_type,
            # HardEvent 顺序由显式 set/wait 配对建模, 不再使用 AIV 顺序兜底。
            sync_mode='explicit',
            **extra,
        ))

    @staticmethod
    def wait_flag(event_id: int, event_type: str, **metadata) -> None:
        """等待硬件事件"""
        from netidsl.device.kernel import get_kernel_context
        ctx = get_kernel_context()
        extra = {k: v for k, v in metadata.items() if v is not None}
        ctx.record_operation(Operation(
            'OP_WAIT_FLAG',
            level='hardware',
            kernel_id=ctx.kernel_id,
            event_id=event_id,
            event_type=event_type,
            # HardEvent 顺序由显式 set/wait 配对建模, 不再使用 AIV 顺序兜底。
            sync_mode='explicit',
            **extra,
        ))

    @staticmethod
    def cache_flush() -> None:
        """刷新数据缓存到 GM（对应 dcci_entire_cache）"""
        from netidsl.device.kernel import get_kernel_context
        ctx = get_kernel_context()
        ctx.record_operation(Operation('OP_CACHE_FLUSH', level='hardware', kernel_id=ctx.kernel_id))
