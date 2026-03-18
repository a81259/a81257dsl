"""信号与显式 wait 假设示例。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import netidsl as nl


def main() -> None:
    rt = nl.create_runtime(rank=0, nranks=2)
    try:
        rt.host_ctx.config_simulation(
            multi_rank_simulation=False,
            wait_assume_strict=True,
        )

        flag_buf = rt.malloc(64)

        @nl.kernel
        def signal_demo(flag: int) -> None:
            nl.signal_set(flag, 1, pe=0)
            nl.signal_add(flag, 1, pe=0)
            nl.signal_wait_until(
                flag,
                "EQ",
                2,
                assume_satisfied=True,
                assume_value=2,
                assume_spins=1,
                assume_source="example",
            )

        ops = rt.launch_kernel(signal_demo, args=(flag_buf,), aiv_num=1)
        print(f"✅ 信号操作完成，共 {len(ops)} 个操作")

        rt.generate("examples/basic/03_signal.pb")
    finally:
        rt.finalize()


if __name__ == "__main__":
    main()
