"""GM/UB 状态追踪模块

仅追踪关键状态（队列指针、分配信息），不存储实际内存内容。
"""

from dataclasses import dataclass, field


@dataclass
class GMState:
    """GM 状态追踪（仅关键指针）"""
    pointers: dict[int, int] = field(default_factory=dict)  # addr -> value

    def read_pointer(self, addr: int) -> int:
        """读 GM 指针（如 RDMA head/tail）"""
        return self.pointers.get(addr, 0)

    def write_pointer(self, addr: int, value: int) -> None:
        """写 GM 指针"""
        self.pointers[addr] = value


@dataclass
class UBState:
    """UB 状态追踪（仅分配信息）"""
    allocated: int = 0  # 已分配字节数
    size: int = 256 * 1024  # 总大小（256KB）

    def allocate(self, size: int) -> None:
        """分配 UB 空间"""
        self.allocated += size
        if self.allocated > self.size:
            raise RuntimeError(f"UB overflow: allocated {self.allocated} > size {self.size}")

    def deallocate(self, size: int) -> None:
        """释放 UB 空间"""
        self.allocated -= size
        if self.allocated < 0:
            raise RuntimeError(f"UB underflow: allocated {self.allocated}")
