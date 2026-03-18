# SHMEM-Style Rank Runtime Refactor Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将 NetiDSL 运行时改为 SHMEM 语义优先的 rank 对象模型: 每个 rank 独立初始化、独立执行、独立产物, 不再依赖单上下文隐式切 rank。

**Architecture:** 引入 `RankRuntime` 作为唯一执行入口, `HostContext` 仅作为 runtime 的内部状态容器。`KernelExecutor` 固定为单 rank 执行路径, 多 rank 由 `main`/runner 在 host 层显式循环创建 runtime。兼容性不是目标, 正确性和语义一致性优先。

**Tech Stack:** Python 3.8+, `pytest`, NetiDSL 现有 `HostContext`/`KernelExecutor`/codegen 管线

---

**Execution Rules**
- 必须遵循 `@superpowers:test-driven-development`。
- 每个任务结束前执行 `@superpowers:verification-before-completion` 最小验证。
- 任务完成即提交, commit 颗粒度保持单一变更。

### Task 1: 锁定 Runtime 目标语义（先写失败测试）

**Files:**
- Create: `tests/unit/test_rank_runtime_contract.py`
- Test: `tests/unit/test_rank_runtime_contract.py`

**Step 1: Write the failing test**

```python
import netidsl as nl


def _non_null_ranks(ops):
    return {op.rank for op in ops if op.rank is not None}


def test_create_runtime_builds_isolated_rank_contexts():
    rt0 = nl.create_runtime(rank=0, nranks=2)
    rt1 = nl.create_runtime(rank=1, nranks=2)
    try:
        b0 = rt0.malloc(64, name="b0")
        b1 = rt1.malloc(64, name="b1")
        assert rt0.rank == 0
        assert rt1.rank == 1
        assert b0.addr != b1.addr
    finally:
        rt0.finalize()
        rt1.finalize()


def test_runtime_launch_kernel_emits_only_current_rank_ops():
    rt = nl.create_runtime(rank=1, nranks=4)
    try:
        sig = rt.malloc(8, name="sig")

        @nl.kernel
        def k(sig_addr: int):
            nl.signal_set(sig_addr, 1, pe=nl.my_pe())

        ops = rt.launch_kernel(k, args=(sig.addr,), aiv_num=1)
        assert _non_null_ranks(ops) == {1}
    finally:
        rt.finalize()
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_rank_runtime_contract.py -q`  
Expected: FAIL, `netidsl` 无 `create_runtime` 或 runtime API 不存在。

**Step 3: Write minimal implementation**

本任务不写生产代码, 只提交失败测试。

**Step 4: Run test to verify it fails as expected**

Run: `uv run pytest tests/unit/test_rank_runtime_contract.py -q`  
Expected: 仍为 FAIL, 且失败原因与目标 API 缺失一致。

**Step 5: Commit**

```bash
git add tests/unit/test_rank_runtime_contract.py
git commit -m "test: add failing contracts for rank runtime api"
```

### Task 2: 引入 RankRuntime 对象并接入执行链路

**Files:**
- Create: `netidsl/host/runtime.py`
- Modify: `netidsl/host/__init__.py`
- Modify: `netidsl/__init__.py`
- Test: `tests/unit/test_rank_runtime_contract.py`

**Step 1: Write the failing test**

在 `tests/unit/test_rank_runtime_contract.py` 追加:

```python
def test_runtime_generate_uses_its_own_context(tmp_path):
    rt = nl.create_runtime(rank=0, nranks=1)
    try:
        buf = rt.malloc(16, name="buf")

        @nl.kernel
        def k(addr: int):
            nl.signal_set(addr, 1, pe=0)

        rt.launch_kernel(k, args=(buf.addr,), aiv_num=1)
        out = tmp_path / "trace"
        rt.generate(str(out))
        assert (tmp_path / "trace.pb").exists()
    finally:
        rt.finalize()
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_rank_runtime_contract.py -q`  
Expected: FAIL, `RankRuntime.generate` 未实现。

**Step 3: Write minimal implementation**

`netidsl/host/runtime.py` 最小实现:

```python
from typing import List
from netidsl.host.context import HostContext
from netidsl.device.kernel import KernelExecutor


class RankRuntime:
    def __init__(self, rank, nranks, heap_base=None, p2p_heap_bases=None, runtime_config=None):
        self.host_ctx = HostContext(rank, nranks, heap_base, p2p_heap_bases, runtime_config=runtime_config or {})

    @property
    def rank(self):
        return self.host_ctx.rank

    def _activate(self):
        import netidsl as nl
        nl._host_context = self.host_ctx

    def malloc(self, size: int, name: str = None):
        return self.host_ctx.malloc(size, name=name)

    def launch_kernel(self, kernel_func, args, aiv_num=1):
        self._activate()
        ops = KernelExecutor(kernel_func, args, aiv_num, self.host_ctx).execute()
        self.host_ctx.kernels.append(ops)
        return ops

    def generate(self, output_path: str):
        self._activate()
        import netidsl as nl
        all_ops: List = []
        for kernel_ops in self.host_ctx.kernels:
            all_ops.extend(kernel_ops)
        from netidsl.codegen.pb_serializer import serialize_trace
        base = output_path.rsplit(".", 1)[0] if "." in output_path else output_path
        serialize_trace(all_ops, self.host_ctx, f"{base}.pb")
        nl._generate_readable_from_pb(f"{base}.pb", base)

    def finalize(self):
        import netidsl as nl
        if getattr(nl, "_host_context", None) is self.host_ctx:
            nl._host_context = None


def create_runtime(rank, nranks, heap_base=None, p2p_heap_bases=None, runtime_config=None):
    return RankRuntime(rank, nranks, heap_base, p2p_heap_bases, runtime_config=runtime_config)
```

`netidsl/__init__.py` 增加导出:

```python
from netidsl.host.runtime import RankRuntime, create_runtime
```

并在 `__all__` 增加:

```python
'RankRuntime', 'create_runtime',
```

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_rank_runtime_contract.py -q`  
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/host/runtime.py netidsl/host/__init__.py netidsl/__init__.py tests/unit/test_rank_runtime_contract.py
git commit -m "feat: add shmem-style rank runtime object api"
```

### Task 3: 执行器强制单 rank 语义（删除隐式跨 rank 执行）

**Files:**
- Modify: `netidsl/device/kernel.py`
- Modify: `tests/unit/test_rank_runtime_contract.py`
- Test: `tests/unit/test_rank_runtime_contract.py`

**Step 1: Write the failing test**

在 `tests/unit/test_rank_runtime_contract.py` 追加:

```python
def test_runtime_launch_ignores_legacy_multi_rank_switch():
    rt = nl.create_runtime(rank=2, nranks=4)
    try:
        rt.host_ctx.sim_config.multi_rank_simulation = True
        sig = rt.malloc(8, name="sig")

        @nl.kernel
        def k(addr: int):
            nl.signal_set(addr, 1, pe=nl.my_pe())

        ops = rt.launch_kernel(k, args=(sig.addr,), aiv_num=1)
        assert _non_null_ranks(ops) == {2}
    finally:
        rt.finalize()
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_rank_runtime_contract.py::test_runtime_launch_ignores_legacy_multi_rank_switch -q`  
Expected: FAIL, 仍出现多 rank 记录。

**Step 3: Write minimal implementation**

`netidsl/device/kernel.py` 改为固定单 rank:

```python
def execute(self) -> List[Operation]:
    return self._execute_single_rank()
```

并删除:
- `_execute_multi_rank`
- `_rewrite_arg_for_rank`
- `execute()` 中对 `multi_rank_simulation` 的分支逻辑

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_rank_runtime_contract.py -q`  
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/device/kernel.py tests/unit/test_rank_runtime_contract.py
git commit -m "refactor: enforce single-rank kernel execution semantics"
```

### Task 4: 在示例层实现显式多 rank 初始化（默认 all ranks）

**Files:**
- Modify: `examples/collective/allgather/allgather.py`
- Create: `tests/unit/test_allgather_runtime_entry.py`
- Test: `tests/unit/test_allgather_runtime_entry.py`

**Step 1: Write the failing test**

`tests/unit/test_allgather_runtime_entry.py`:

```python
from examples.collective.allgather import allgather as ag


def test_parse_args_defaults_to_all_ranks_mode(monkeypatch):
    monkeypatch.setattr("sys.argv", ["allgather.py"])
    args = ag._parse_args()
    assert args.mode == "all"
    assert args.rank is None
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_allgather_runtime_entry.py -q`  
Expected: FAIL, `_parse_args` 无 `mode` 或无该行为。

**Step 3: Write minimal implementation**

`examples/collective/allgather/allgather.py` 将 `main` 改为:

```python
parser.add_argument("--mode", choices=["all", "single"], default="all")
parser.add_argument("--rank", type=int, default=None)
...
if args.mode == "single":
    if args.rank is None:
        raise ValueError("--rank is required when --mode single")
    ranks = [args.rank]
else:
    ranks = list(range(args.nranks))

for rank in ranks:
    rt = nl.create_runtime(rank=rank, nranks=args.nranks, p2p_heap_bases=p2p_heap_bases)
    try:
        input_buf = rt.malloc(data_size, name="input_buf")
        output_buf = rt.malloc(data_size * args.nranks, name="output_buf")
        symm_buf = rt.malloc(data_size, name="symm_buf")
        sync_buf = rt.malloc(256, name="sync_buf")
        ops = allgather(input_buf, output_buf, symm_buf, sync_buf, data_size, aiv_num=args.aiv_num, runtime=rt)
        rt.generate(f"examples/collective/allgather/allgather.rank{rank}")
    finally:
        rt.finalize()
```

并将 `allgather(...)` 函数签名改为显式接收 `runtime`:

```python
def allgather(..., runtime) -> list:
    return runtime.launch_kernel(...)
```

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_allgather_runtime_entry.py -q`  
Expected: PASS。

**Step 5: Commit**

```bash
git add examples/collective/allgather/allgather.py tests/unit/test_allgather_runtime_entry.py
git commit -m "refactor: run allgather by explicit per-rank runtime initialization"
```

### Task 5: 更新文档为 Runtime 对象模型并移除误导描述

**Files:**
- Modify: `README.md`
- Modify: `docs/handbook/sections/00_summary.md`
- Modify: `docs/handbook/sections/01_usage_and_workflow.md`
- Modify: `docs/handbook/sections/02_architecture_and_runtime.md`
- Modify: `docs/knowledge/PRIMITIVES.md`
- Test: `tests/unit/test_rank_runtime_contract.py`

**Step 1: Write the failing test**

在 `tests/unit/test_rank_runtime_contract.py` 追加:

```python
def test_public_api_exports_rank_runtime():
    assert hasattr(nl, "RankRuntime")
    assert hasattr(nl, "create_runtime")
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_rank_runtime_contract.py::test_public_api_exports_rank_runtime -q`  
Expected: FAIL, 若导出未齐全。

**Step 3: Write minimal implementation**

更新文档关键表述:
- 将“`init` 一次模拟所有 rank”改为“每个 rank 独立 runtime 对象初始化”。
- 在使用流程中新增标准示例:

```python
rt = nl.create_runtime(rank=rank, nranks=nranks)
buf = rt.malloc(1024, name="buf")
ops = rt.launch_kernel(kernel_fn, args=(buf,), aiv_num=1)
rt.generate(f"output.rank{rank}")
rt.finalize()
```

删除或标记过时描述:
- `multi_rank_simulation` 自动模拟所有 rank
- 单全局上下文 implicit rank 重写

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_rank_runtime_contract.py -q`  
Expected: PASS。

**Step 5: Commit**

```bash
git add README.md docs/handbook/sections/00_summary.md docs/handbook/sections/01_usage_and_workflow.md docs/handbook/sections/02_architecture_and_runtime.md docs/knowledge/PRIMITIVES.md tests/unit/test_rank_runtime_contract.py
git commit -m "docs: switch architecture and workflow docs to rank runtime model"
```

### Task 6: 全量验证与收尾

**Files:**
- Modify: `docs/plans/2026-02-25-shmem-rank-runtime-refactor.md` (记录执行结果)
- Test: `tests/unit/`

**Step 1: Write the failing test**

本任务无新增测试代码, 直接运行现有测试作为验收门槛。

**Step 2: Run test to verify current failures**

Run: `uv run pytest tests/unit -q`  
Expected: 若存在失败, 逐项修复直到通过。

**Step 3: Write minimal implementation**

仅修复因本次重构引入的问题:
- 旧示例入口与新 runtime API 不一致
- 依赖 `_host_context` 的路径未在 runtime 激活
- 文档命令与真实 CLI 参数不一致

**Step 4: Run test to verify it passes**

Run:
- `uv run pytest tests/unit -q`
- `python3 examples/collective/allgather/allgather.py --mode single --rank 0 --nranks 4`
- `python3 examples/collective/allgather/allgather.py --mode all --nranks 4`

Expected:
- 单测通过
- 两条示例命令成功生成 `allgather.rank*.pb/csv/json/html`

**Step 5: Commit**

```bash
git add -A
git commit -m "refactor: finalize shmem-style rank runtime execution model"
```

## Out of Scope
- 不处理真实多进程 launcher（MPI/torchrun）接入。
- 不修改硬件事件建模语义（L3 分解逻辑保持不变）。
- 不引入新的配置文件系统。

## Acceptance Criteria
- 不再依赖“单上下文 + 执行期隐式切 rank”。
- 每个 rank 的初始化、分配、执行、输出都由 `RankRuntime` 实例承载。
- allgather 示例默认可显式跑 all ranks, 且可单 rank 调试。
- 文档中的 API/流程与代码一致。

## Execution Result (2026-02-26)
- Task 1~6 已完成。
- 验证:
  - `UV_CACHE_DIR=/tmp/uv-cache uv run pytest tests/unit -q` -> `135 passed in 0.58s`
  - `UV_CACHE_DIR=/tmp/uv-cache uv run python examples/collective/allgather/allgather.py --mode single --rank 0 --nranks 4` -> 成功
  - `UV_CACHE_DIR=/tmp/uv-cache uv run python examples/collective/allgather/allgather.py --mode all --nranks 4` -> rank0~rank3 全部成功
- 收敛修复:
  - 将 `tests/unit/test_address_global_semantics.py` 改为显式 `RankRuntime` 语义, 移除对旧多 rank 隐式执行路径的依赖。
  - 将 `tests/unit/test_allgather_example_origin.py` 迁移到 `allgather(runtime, ...)` 新接口。
  - 修复 `generate()` 路径解析: 仅识别 `.pb/.csv/.json/.html` 为扩展名, 避免 `allgather.rank0` 被误裁剪为 `allgather`。
  - 新增回归测试 `test_runtime_generate_keeps_dotted_basename` 防止产物前缀回退。
