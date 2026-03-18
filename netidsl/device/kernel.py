"""Device Kernel 系统"""

from typing import Callable, List, Optional, TYPE_CHECKING
from netidsl.core.operation import Operation
from netidsl.device.decomposition_policy import (
    default_l3_placeholder_op_type,
    get_primitive_policy,
)
from netidsl.hardware.memory import GMState, UBState

if TYPE_CHECKING:
    from netidsl.host.context import HostContext

_kernel_context: Optional['KernelContext'] = None


def kernel(func: Callable) -> Callable:
    """标记函数为 Device Kernel"""
    func._is_kernel = True
    return func


class KernelContext:
    """Kernel 执行上下文"""

    def __init__(self, aiv_idx: int, aiv_num: int, rank: int, nranks: int, kernel_id: str) -> None:
        self.aiv_idx: int = aiv_idx
        self.aiv_num: int = aiv_num
        self.rank: int = rank
        self.nranks: int = nranks
        self.kernel_id: str = kernel_id
        self.operations: List[Operation] = []
        self.current_primitive_op_id: Optional[str] = None
        self._op_seq: int = 0

        # Device 侧状态
        self.gm_state: GMState = GMState()
        self.ub_state: UBState = UBState()

        # RDMA 队列地址映射 (pe, qp_idx) -> GM addr
        self.rdma_head_addrs: dict[tuple[int, int], int] = {}
        self.rdma_tail_addrs: dict[tuple[int, int], int] = {}

    def _op_id_prefix(self) -> str:
        """op_id 前缀统一为 r_k_v（rank/kernel_seq/vector_idx）。"""
        kernel_seq = 0
        # 新格式 kernel_id: r{rank}_k{seq}_v{aiv}
        if self.kernel_id and "_k" in self.kernel_id:
            try:
                kernel_seq = int(self.kernel_id.split("_k", 1)[1].split("_", 1)[0])
            except (ValueError, IndexError):
                kernel_seq = 0
        return f"r{self.rank}_k{kernel_seq}_v{self.aiv_idx}"

    def record_operation(self, op: Operation) -> None:
        """记录操作"""
        if op.op_id is None:
            op.op_id = f"{self._op_id_prefix()}_op{self._op_seq}"
            self._op_seq += 1
        if op.rank is None:
            op.rank = self.rank
        if op.aiv_idx is None:
            op.aiv_idx = self.aiv_idx
        if op.level == 'primitive':
            self.current_primitive_op_id = op.op_id
        elif op.level == 'hardware' and op.parent_op_id is None:
            op.parent_op_id = self.current_primitive_op_id
        self.operations.append(op)

    def alloc_op_id(self) -> str:
        """预分配 op_id（用于先绑定 parent，再延后记录 primitive）。"""
        op_id = f"{self._op_id_prefix()}_op{self._op_seq}"
        self._op_seq += 1
        return op_id

    def ensure_l3_coverage(self) -> None:
        """为每个 L2 primitive 保证 L3 语义可解释（真实或占位）。"""
        base_ops = list(self.operations)
        hardware_by_parent = {
            op.parent_op_id for op in base_ops
            if op.level == 'hardware' and op.parent_op_id
        }

        new_ops: List[Operation] = []
        for op in base_ops:
            new_ops.append(op)
            if op.level != 'primitive' or op.op_id is None:
                continue

            mode, reason = get_primitive_policy(op)
            # delegated: semantic wrapper primitive, concrete L3 is emitted by nested primitives.
            if mode == 'delegated':
                continue
            has_hw = op.op_id in hardware_by_parent
            need_placeholder = (mode == 'placeholder') or ((mode in ('full', 'native_l3')) and not has_hw)
            if not need_placeholder:
                continue

            gap_reason = reason if mode == 'placeholder' else f"Expected hardware decomposition missing: {reason}"
            placeholder_op_type = default_l3_placeholder_op_type(op.op_type)
            placeholder_op = Operation(
                op_type=placeholder_op_type,
                level='hardware',
                kernel_id=self.kernel_id,
                parent_op_id=op.op_id,
                model_status='placeholder',
                gap_reason=gap_reason,
                primitive_op_type=op.op_type,
                decomposition_mode=mode,
            )
            placeholder_op.op_id = self.alloc_op_id()
            placeholder_op.rank = self.rank
            placeholder_op.aiv_idx = self.aiv_idx
            new_ops.append(placeholder_op)

        self.operations = new_ops


def get_kernel_context() -> Optional['KernelContext']:
    """获取当前 Kernel 上下文"""
    return _kernel_context


def set_kernel_context(ctx: 'KernelContext') -> None:
    """设置 Kernel 上下文"""
    global _kernel_context
    _kernel_context = ctx


class KernelExecutor:
    """Kernel 执行器（模拟多 AIV 并行执行）"""

    def __init__(self, kernel_func: Callable, args: tuple, aiv_num: int, host_ctx: 'HostContext') -> None:
        self.kernel_func: Callable = kernel_func
        self.args: tuple = args
        self.aiv_num: int = aiv_num
        self.host_ctx: 'HostContext' = host_ctx
        self._kernel_seq: int = 0

    def _new_kernel_id(self, rank: int, aiv_idx: int) -> str:
        kernel_id = f"r{rank}_k{self._kernel_seq}_v{aiv_idx}"
        self._kernel_seq += 1
        return kernel_id

    def execute(self) -> List[Operation]:
        """模拟多 AIV 并行执行（需要执行 aiv_num 次）"""
        return self._execute_single_rank()

    def _execute_single_rank(self) -> List[Operation]:
        """单 rank 仿真（仅当前 rank）"""
        all_operations: List[Operation] = []

        for aiv_idx in range(self.aiv_num):
            kernel_id = self._new_kernel_id(self.host_ctx.rank, aiv_idx)
            ctx: KernelContext = KernelContext(
                aiv_idx=aiv_idx,
                aiv_num=self.aiv_num,
                rank=self.host_ctx.rank,
                nranks=self.host_ctx.nranks,
                kernel_id=kernel_id
            )
            # 初始化 RDMA 队列地址（模拟 GM 中的地址）
            self._init_rdma_addrs(ctx)
            set_kernel_context(ctx)

            ctx.record_operation(Operation('OP_KERNEL_START', level='kernel', kernel_id=kernel_id))

            # 执行 Kernel（每个 AIV 执行一次）
            self.kernel_func(*self.args)
            ctx.ensure_l3_coverage()

            ctx.record_operation(Operation('OP_KERNEL_END', level='kernel', kernel_id=kernel_id))

            # 收集操作（标记 AIV 索引）
            for op in ctx.operations:
                if op.kernel_id is None:
                    op.kernel_id = kernel_id
            all_operations.extend(ctx.operations)

        return all_operations

    def _init_rdma_addrs(self, ctx: KernelContext) -> None:
        """初始化 RDMA 队列地址（模拟 GM 中的地址）"""
        # 为每个 PE 分配 head/tail 地址（使用虚拟地址）
        base_addr = 0x1000000  # 起始地址
        for pe in range(self.host_ctx.nranks):
            for qp_idx in range(1):  # 目前只支持 qp_idx=0
                head_addr = base_addr + (pe * 2 + qp_idx * 2) * 8
                tail_addr = head_addr + 8
                ctx.rdma_head_addrs[(pe, qp_idx)] = head_addr
                ctx.rdma_tail_addrs[(pe, qp_idx)] = tail_addr
