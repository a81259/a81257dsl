"""AllGather 示例（original 语义）测试。"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import netidsl as nl


def _load_allgather_module() -> ModuleType:
    repo_root = Path(__file__).resolve().parents[2]
    module_path = repo_root / "examples/collective/allgather/allgather.py"
    spec = importlib.util.spec_from_file_location("allgather_example", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_allgather_example_uses_wait_then_get_with_peer_ptr():
    module = _load_allgather_module()
    p2p_heap_bases = {rank: ((0x10 + rank) << 40) for rank in range(4)}

    rt = nl.create_runtime(rank=0, nranks=4, p2p_heap_bases=p2p_heap_bases)
    try:
        input_buf = rt.malloc(4096)
        output_buf = rt.malloc(4096 * 4)
        symm_buf = rt.malloc(4096)
        sync_buf = rt.malloc(256)

        ops = module.allgather(rt, input_buf, output_buf, symm_buf, sync_buf, 4096, aiv_num=16)

        wait_ops = [op for op in ops if op.op_type == "OP_SIGNAL_WAIT_UNTIL"]
        get_ops = [op for op in ops if op.op_type == "OP_GET_NBI"]
        assert wait_ops, "读阶段必须包含 signal_wait_until"
        assert get_ops, "读阶段必须包含 get_nbi"

        # 等待语义键应包含远端 owner_pe + 对称虚拟地址。
        assert any(op.params.get("sig_owner_pe") == 1 for op in wait_ops)
        assert all("sig_addr" in op.params for op in wait_ops)

        # 对同一 kernel，wait 应在 get 之前。
        first_get_idx = next(i for i, op in enumerate(ops) if op.op_type == "OP_GET_NBI")
        first_wait_idx = next(i for i, op in enumerate(ops) if op.op_type == "OP_SIGNAL_WAIT_UNTIL")
        assert first_wait_idx < first_get_idx
    finally:
        rt.finalize()
