"""屏障与 team handle 示例。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import netidsl as nl


def main() -> None:
    rt = nl.create_runtime(rank=0, nranks=4)
    try:
        rt.host_ctx.config_simulation(multi_rank_simulation=False)
        team_even = rt.host_ctx.team_registry.create("EVEN", [0, 2])

        @nl.kernel
        def barrier_demo() -> None:
            nl.barrier_core()
            nl.barrier_all()
            nl.barrier(team=team_even)

        ops = rt.launch_kernel(barrier_demo, args=(), aiv_num=4)
        print(f"✅ 屏障同步完成，共 {len(ops)} 个操作")

        rt.generate("examples/basic/04_barrier.pb")
    finally:
        rt.finalize()


if __name__ == "__main__":
    main()
