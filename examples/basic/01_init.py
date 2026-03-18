"""初始化、配置与 team handle 示例。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import netidsl as nl


def main() -> None:
    rt = nl.create_runtime(rank=0, nranks=2)
    try:
        host = rt.host_ctx
        host.hw_config.set_gm_size(32 * 1024 * 1024 * 1024)
        host.hw_config.set_ub_size(256 * 1024)
        host.hw_config.set_aiv_num(8)
        host.hw_config.set_ub_dma_max_size(128 * 1024)
        host.config_simulation(
            multi_rank_simulation=False,
            wait_assume_strict=False,
        )

        for src_pe in range(2):
            for dst_pe in range(2):
                if src_pe != dst_pe:
                    host.set_topology(src_pe, dst_pe, "RDMA")

        team_io = host.team_registry.create("IO", [0, 1])
        print(f"✅ 初始化成功, team={team_io.name}, team_size={len(host.team_registry.members(team_io))}")
    finally:
        rt.finalize()


if __name__ == "__main__":
    main()
