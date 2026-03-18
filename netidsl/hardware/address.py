"""地址转换模块"""


class AddressTranslator:
    """地址转换器：将本地地址转换为远端地址"""

    PREFIX_SHIFT = 40
    PREFIX_SPAN = 1 << PREFIX_SHIFT

    def __init__(self, host_context):
        self.host_context = host_context

    def translate(self, local_addr, pe):
        """将本地地址转换为远端地址

        Args:
            local_addr: 本地地址（可以是 Buffer 或 int）
            pe: 目标 PE 编号

        Returns:
            远端物理地址（int）
        """
        # 提取地址
        from netidsl.core.buffer import Buffer
        if isinstance(local_addr, Buffer):
            addr = local_addr.addr
        else:
            addr = local_addr

        if pe not in self.host_context.p2p_heap_bases:
            raise ValueError(f"PE {pe} has no p2p heap base mapping")
        target_base = self.host_context.p2p_heap_bases[pe]
        span = int(self.host_context.heap_offset)
        lo = int(self.host_context.heap_base)
        hi = lo + span

        # 本地对称区地址（默认当前 rank 分配得到的地址）。
        if span > 0 and lo <= addr < hi:
            offset = addr - lo
            return target_base + offset

        # 模板地址: prefix==0，低 40 位为 offset。
        if 0 <= addr < self.PREFIX_SPAN:
            return target_base + addr

        # 已是某个 owner 的全局地址: 使用对称区跨度做 owner 区间解析再换 owner。
        if span > 0:
            for base in self.host_context.p2p_heap_bases.values():
                if base <= addr < base + span:
                    return target_base + (addr - base)

        # 固定地址或非对称地址保持原样。
        return addr

    def resolve_for_pe(self, addr, pe):
        """将地址解析到指定 owner 的全局地址。

        规则:
        - 如果地址落在对称模板区间 [heap_base, heap_base + heap_offset), 则按 pe 做翻译。
        - 否则认为地址已是全局地址或固定地址，原样返回。
        """
        from netidsl.core.buffer import Buffer
        raw = addr.addr if isinstance(addr, Buffer) else addr

        return self.translate(raw, pe)

    def reverse_translate(self, remote_addr):
        """将远端物理地址反解为 (owner_pe, 本地对称虚拟地址)。

        返回:
            (pe, local_vaddr) 或 None(不在对称堆范围内)。

        说明:
            当 p2p_heap_bases 存在重叠区间且地址命中多个 PE 时，直接报错，
            强制调用方在更高层消除歧义。
        """
        addr = remote_addr
        span = int(self.host_context.heap_offset)
        if span <= 0:
            return None

        matches = []
        for pe, base in self.host_context.p2p_heap_bases.items():
            if base <= addr < base + span:
                local_vaddr = self.host_context.heap_base + (addr - base)
                matches.append((pe, local_vaddr))

        if not matches:
            return None
        if len(matches) > 1:
            raise ValueError(
                f"Address 0x{addr:x} is ambiguous across PE bases: "
                + ", ".join(str(pe) for pe, _ in matches)
            )
        return matches[0]
