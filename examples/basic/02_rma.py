"""RMA 与 scoped quiet(handle) 示例。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import netidsl as nl


def main() -> None:
    rt = nl.create_runtime(rank=0, nranks=2)
    try:
        rt.host_ctx.config_simulation(multi_rank_simulation=False)
        rt.host_ctx.hw_config.set_ub_dma_max_size(256)

        src_buf = rt.malloc(1024)
        dst_buf = rt.malloc(1024)

        @nl.kernel
        def rma_demo(src: int, dst: int, size: int) -> None:
            # 显式引擎 + scoped quiet: 只等待目标 handle 对应的数据流。
            h_rdma = nl.put_nbi(dst, src, size // 2, pe=1, engine="RDMA")
            h_sdma = nl.put_nbi(dst + size // 2, src + size // 2, size // 2, pe=1, engine="SDMA")
            nl.quiet(handle=h_rdma)
            nl.quiet(handle=h_sdma)

            h_mte_get = nl.get_nbi(dst, src, size // 2, pe=1, engine="MTE")
            nl.quiet(handle=h_mte_get)

        ops = rt.launch_kernel(rma_demo, args=(src_buf, dst_buf, 1024), aiv_num=1)
        print(f"✅ RMA 操作完成，共 {len(ops)} 个操作")

        rt.generate("examples/basic/02_rma.pb")
    finally:
        rt.finalize()


if __name__ == "__main__":
    main()
