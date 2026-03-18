"""Buffer 类 - 内存缓冲区表示"""


class Buffer:
    """表示一个内存缓冲区（GM 或 UB）"""

    _next_addr = 0x01000000

    def __init__(self, size, addr=None, mem_type='GM', name=None):
        self.size = size
        self.addr = addr if addr is not None else self._auto_alloc()
        self.mem_type = mem_type  # 'GM' or 'UB'
        self.name = name

    @classmethod
    def _auto_alloc(cls):
        """自动分配地址"""
        addr = cls._next_addr
        cls._next_addr += 0x01000000
        return addr

    def __add__(self, offset):
        """支持地址偏移"""
        return Buffer(self.size - offset, self.addr + offset, self.mem_type, self.name)

    def __repr__(self):
        base = f"Buffer(size={self.size}, addr=0x{self.addr:x}, type={self.mem_type}"
        if self.name:
            base += f", name={self.name}"
        return base + ")"
