"""AllGather runtime entry 参数与入口行为测试。"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace

import pytest


def _load_allgather_module() -> ModuleType:
    repo_root = Path(__file__).resolve().parents[2]
    module_path = repo_root / "examples/collective/allgather/allgather.py"
    spec = importlib.util.spec_from_file_location("allgather_runtime_example", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_parse_args_defaults_to_all_ranks_mode():
    module = _load_allgather_module()

    args = module._parse_args([])

    assert args.mode == "all"
    assert args.rank is None


def test_parse_args_single_mode_requires_rank():
    module = _load_allgather_module()

    with pytest.raises(SystemExit):
        module._parse_args(["--mode", "single"])


def test_parse_args_single_mode_accepts_rank():
    module = _load_allgather_module()

    args = module._parse_args(["--mode", "single", "--rank", "2", "--nranks", "4"])

    assert args.mode == "single"
    assert args.rank == 2


@pytest.mark.parametrize("nranks", [0, -1])
def test_parse_args_rejects_non_positive_nranks(nranks: int):
    module = _load_allgather_module()

    with pytest.raises(SystemExit):
        module._parse_args(["--nranks", str(nranks)])


def test_resolve_ranks_matches_mode_contract():
    module = _load_allgather_module()

    assert module._resolve_ranks("all", rank=None, nranks=4) == [0, 1, 2, 3]
    assert module._resolve_ranks("single", rank=2, nranks=4) == [2]


def test_main_output_strategy_baseline_and_per_rank(monkeypatch):
    module = _load_allgather_module()

    args = SimpleNamespace(
        mode="all",
        rank=None,
        nranks=3,
        data_size=64,
        aiv_num=4,
        output="examples/collective/allgather/allgather.pb",
        per_rank_output=True,
    )
    monkeypatch.setattr(module, "_parse_args", lambda argv=None: args)

    generated: dict[int, list[str]] = {}

    class _FakeRuntime:
        def __init__(self, rank: int):
            self.rank = rank
            self._next_addr = 0x1000
            generated[rank] = []

        def malloc(self, size: int, name: str = ""):
            del size, name
            addr = self._next_addr
            self._next_addr += 0x100
            return SimpleNamespace(addr=addr)

        def generate(self, output_path: str) -> None:
            generated[self.rank].append(output_path)

        def finalize(self) -> None:
            pass

    monkeypatch.setattr(module.nl, "create_runtime", lambda rank, nranks, p2p_heap_bases: _FakeRuntime(rank))
    monkeypatch.setattr(module, "allgather", lambda *args, **kwargs: [SimpleNamespace(op_type="OP_DUMMY")])

    module.main()

    assert generated[0] == [
        "examples/collective/allgather/allgather.pb",
        "examples/collective/allgather/allgather.rank0.pb",
    ]
    assert generated[1] == ["examples/collective/allgather/allgather.rank1.pb"]
    assert generated[2] == ["examples/collective/allgather/allgather.rank2.pb"]
