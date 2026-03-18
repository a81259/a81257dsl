# NetiDSL L2/L3 Functionality & Robustness Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 基于 ` references ` 的证据, 修复 NetiDSL 在 L2/L3 上的功能缺口与健壮性问题, 优先完成前端功能真实性, 再补 simulator, 最后补整体鲁棒性。

**Architecture:** 采用“证据驱动建模”: 先把前端 L2 语义与 L3 操作链补全（team/handle/queue 完成语义）, 再让 simulator 消化新增 L3 事件与依赖, 最后通过 trace 契约检查与序列化回归锁定行为。资源准备阶段不做时延建模, 仅在语义上保留必要状态与关联键。

**Tech Stack:** Python 3.8+, `pytest`, NetiDSL (`device`/`hardware`/`simulator`/`codegen`), protobuf

---

**Execution Rules**
- 必须遵循 `@superpowers:test-driven-development`。
- 每个任务结束前执行 `@superpowers:verification-before-completion` 最小验证。
- 每个任务独立提交, commit 粒度保持单一改动。

**Priority Split**
- P0: 前端功能性（Task 1, 3-6；Task 2 已移除）
- P1: simulator 功能性（Task 7-8）
- P2: 整体健壮性（Task 9-10）

**Task Dependency (hard order)**
- Task 1 -> Task 3 -> Task 4 -> Task 5 -> Task 6 -> Task 7 -> Task 8 -> Task 9 -> Task 10
- 约束理由: Task 3/4 先建立 team/handle 语义, Task 5 才能输出完整 L3 链, Task 7/8 才能正确映射和推导依赖。

## Milestones & Exit Criteria

- M0 Baseline Ready:
  - `uv run pytest tests/unit -q` 至少通过当前主线基准, 且无与本计划无关的新增失败。
  - 确认 ` references/shmem/src/device `、` references/driver/src `、` references/pto-isa/include ` 证据路径可读。
- M1 Frontend Truthfulness (P0 done):
  - Task 1, 3, 4, 5, 6 完成并提交。
  - `uv run pytest tests/unit/test_frontend_validation_rules.py -q`
  - `uv run pytest tests/unit/test_team_registry_primitives.py -q`
  - `uv run pytest tests/unit/test_nbi_handle_and_quiet_scope.py -q`
  - `uv run pytest tests/unit/test_rdma_sdma_l3_detail.py -q`
  - `uv run pytest tests/unit/test_cross_rank_sync_wait_mode.py -q`
- M2 Simulator Correctness (P1 done):
  - Task 7, 8 完成并提交。
  - `uv run pytest tests/unit/test_simulator_op_mapper_l3_detail.py -q`
  - `uv run pytest tests/unit/test_simulator_queue_dependencies.py -q`
- M3 Robustness & Contract (P2 done):
  - Task 9, 10 完成并提交。
  - `uv run pytest tests/unit/test_trace_serialization.py -q`
  - `uv run pytest tests/unit/test_trace_contract_checker.py -q`
- M4 Final Gate:
  - 执行 Final Verification Gate 全量命令并全部通过。

## Execution Guardrails

- 严格 TDD: 先写失败测试, 再最小实现, 再收敛重构。
- 每次只改一个 task 的文件集合, 禁止跨 task 混改。
- 每个 commit 必须带对应测试命令与 PASS 证据。
- 若新增实现与证据冲突, 立即以 ` references/shmem/src/device ` 为准回退该实现。
- 本阶段不引入资源准备时延模型, 仅保留语义字段与关联键。

## Reference Evidence Index（用于任务引用）

- E1: ` references/shmem/include/device/gm2gm/engine/shmem_device_sdma.h:23 `（SDMA UB 参数: 至少 64B 且 64B 对齐）
- E2: ` references/shmem/include/device/gm2gm/engine/shmem_device_sdma.h:31 `（SDMA AIV 通道上限: 不超过 40）
- E3: ` references/shmem/include/device/gm2gm/engine/shmem_device_rdma.h:32 `（RDMA 对同一 PE 并发限制）
- E4: ` references/pto-isa/include/pto/npu/a2a3/TSync.hpp:125 `（TSYNC 单 op 仅支持向量流水线）
- E5: ` references/pto-isa/include/pto/npu/a2a3/TLoad.hpp:450 `（TLOAD 对 dtype/layout/shape 的严格约束入口）
- E6: ` references/runtime/src/runtime/c/feature/src/stream.c:44 `（stream 创建时分配 sq/cq）
- E7: ` references/runtime/src/runtime/c/feature/src/stream.c:55 `（stream 销毁时释放 sq/cq）
- E8: ` references/driver/src/ascend_hal/trs/core/trs_interface.c:199 `（halSqCqAllocate 按连接类型选择路径）
- E9: ` references/driver/src/ascend_hal/trs/core/trs_sqcq.c:1491 `（sq credit 检查, head/tail 约束）
- E10: ` references/driver/src/ascend_hal/trs/core/trs_sqcq.c:1588 `（sq doorbell 更新）
- E11: ` references/driver/src/ascend_hal/esched/comm/event_sched.c:636 `（wait_event 的阻塞/超时流程）
- E12: ` references/shmem/src/device/gm2gm/engine/shmem_device_rdma.hpp:122 `（RDMA post_send 构建 WQE/更新 head/doorbell）
- E13: ` references/shmem/src/device/gm2gm/engine/shmem_device_rdma.hpp:233 `（RDMA quiet 通过 poll_cq 对齐完成）
- E14: ` references/shmem/src/device/gm2gm/engine/shmem_device_sdma.hpp:170 `（SDMA post_send: SQE 提交+ring doorbell）
- E15: ` references/shmem/src/device/gm2gm/engine/shmem_device_sdma.hpp:135 `（SDMA quiet 轮询完成）
- E16: ` references/shmem/src/device/team/shmem_device_team.hpp:49 `（team_translate_pe 真实映射语义）
- E17: ` references/shmem/include/device/gm2gm/shmem_device_cc.h:57 `（barrier(team) 完成与可见性语义）
- E18: ` references/shmem/include/device/gm2gm/shmem_device_mo.h:24 `（quiet/fence 完成语义）
- E19: ` references/shmem/src/device/gm2gm/shmemi_device_cc_kernel.cpp:40 `（handle_wait_on_stream 语义）
- E20: ` references/runtime/src/platform/platform_config/cann/Ascend910B3.ini:26 `（stream 数量/深度资源上限配置示例）
- E21: ` references/shmem/include/host_device/shmem_common_types.h:281 `（`aclshmem_handle_t` 句柄类型定义入口）
- E22: ` references/shmem/include/host_device/shmem_common_types.h:282 `（句柄用于 non-blocking API synchronization）
- E23: ` references/shmem/src/device/gm2gm/shmemi_device_cc_kernel.h:22 `（`aclshmemi_handle_wait_on_stream` 接口声明）
- E24: ` references/shmem/src/device/gm2gm/shmemi_device_cc_kernel.cpp:43 `（wait kernel 消费 `handle.team_id`）

---

### Task 1: 建立统一前端合法性校验层（P0）

**Reference Evidence:** E1, E2, E3, E4, E5

**Files:**
- Create: `netidsl/device/validation.py`
- Modify: `netidsl/device/primitives/rma.py`
- Modify: `netidsl/device/primitives/sync.py`
- Modify: `netidsl/device/primitives/signal.py`
- Test: `tests/unit/test_frontend_validation_rules.py`

**Step 1: Write the failing test**

```python
import pytest
import netidsl as nl


def _init():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)


def _finalize():
    nl.finalize()


def test_put_nbi_rejects_non_positive_size():
    _init()
    src = nl.malloc(16)
    dst = nl.malloc(16)

    @nl.kernel
    def k():
        nl.put_nbi(dst, src, 0, pe=1, engine="MTE")

    with pytest.raises(ValueError, match="size"):
        nl.launch_kernel(k, args=(), aiv_num=1)
    _finalize()


def test_put_nbi_rejects_invalid_pe():
    _init()
    src = nl.malloc(16)
    dst = nl.malloc(16)

    @nl.kernel
    def k():
        nl.put_nbi(dst, src, 8, pe=7, engine="RDMA")

    with pytest.raises(ValueError, match="pe"):
        nl.launch_kernel(k, args=(), aiv_num=1)
    _finalize()
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_frontend_validation_rules.py -q`
Expected: FAIL, 目前 `size<=0`/越界 `pe` 未统一拦截。

**Step 3: Write minimal implementation**

```python
# netidsl/device/validation.py
VALID_CMP = {"EQ", "NE", "LT", "LE", "GT", "GE"}


def validate_size(size: int) -> None:
    if int(size) <= 0:
        raise ValueError(f"size must be > 0, got {size}")


def validate_pe(pe: int, nranks: int) -> None:
    if int(pe) < 0 or int(pe) >= int(nranks):
        raise ValueError(f"pe out of range: pe={pe}, nranks={nranks}")


def validate_cmp(cmp: str) -> str:
    c = str(cmp).upper()
    if c not in VALID_CMP:
        raise ValueError(f"Unsupported comparator: {cmp}")
    return c
```

在 `rma.py`/`sync.py`/`signal.py` 接入这些校验函数。

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_frontend_validation_rules.py -q`
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/device/validation.py netidsl/device/primitives/rma.py netidsl/device/primitives/sync.py netidsl/device/primitives/signal.py tests/unit/test_frontend_validation_rules.py
git commit -m "feat: add unified frontend validation for l2 primitives"
```

### Task 2: Topology 驱动 engine 决策进入执行链（P0）- 已移除

**Decision:** 按需求简化, 该任务不执行。

**Policy Update:**
- 用户每次调用 RMA 显式传入 `engine`。
- 前端不做“引擎是否受支持”的判定, 仅保证参数完整性（如 `size`、`pe`、`cmp`）。
- `topology` 暂不进入 engine 决策链。

### Task 3: Team 注册与句柄语义替换 list 临时语义（P0）

**Reference Evidence:** E16, E17

**Files:**
- Create: `netidsl/host/team.py`
- Modify: `netidsl/host/context.py`
- Modify: `netidsl/device/primitives/address.py`
- Modify: `netidsl/device/primitives/sync.py`
- Modify: `netidsl/__init__.py`
- Test: `tests/unit/test_team_registry_primitives.py`

**Step 1: Write the failing test**

```python
import netidsl as nl


def test_team_handle_translate_and_barrier_metadata():
    nl.init(rank=1, nranks=4)
    team_a = nl.create_team("A", [1, 3])
    team_b = nl.create_team("B", [0, 1, 2])

    assert nl.team_my_pe(team_a) == 0
    assert nl.team_n_pes(team_a) == 2
    assert nl.team_translate_pe(team_a, 0, team_b) == 1

    @nl.kernel
    def k():
        nl.barrier(team=team_a)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    barrier = next(op for op in ops if op.op_type == "OP_BARRIER_TEAM")
    assert barrier.params["team"] == "A"
    assert barrier.params["team_members"] == [1, 3]
    nl.finalize()
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_team_registry_primitives.py -q`
Expected: FAIL, 当前无 `create_team` API, `team` 仅支持 list/tuple/WORLD。

**Step 3: Write minimal implementation**

```python
# netidsl/host/team.py
from dataclasses import dataclass


@dataclass(frozen=True)
class TeamHandle:
    name: str


class TeamRegistry:
    def __init__(self, nranks: int):
        self._nranks = nranks
        self._teams = {"WORLD": list(range(nranks))}

    def create(self, name: str, members):
        self._teams[str(name)] = [int(x) for x in members]
        return TeamHandle(str(name))

    def members(self, team):
        key = team.name if isinstance(team, TeamHandle) else str(team)
        return list(self._teams[key])
```

在 `HostContext` 挂载 `team_registry`; 在 `address.py`/`sync.py` 统一通过 registry 解析 team。

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_team_registry_primitives.py -q`
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/host/team.py netidsl/host/context.py netidsl/device/primitives/address.py netidsl/device/primitives/sync.py netidsl/__init__.py tests/unit/test_team_registry_primitives.py
git commit -m "feat: add team registry and handle-based team semantics"
```

### Task 4: 引入 NBI handle 与 scoped quiet 完成语义（P0）

**Reference Evidence:** E11, E18, E19, E21, E22, E23, E24

**SHMEM Handle Basis:** `aclshmem_handle_t` 在 SHMEM 中被定义为 non-blocking 同步句柄, 并通过 `aclshmemi_handle_wait_on_stream` 在 stream 上等待该句柄对应域完成, 因此 NetiDSL 在 L2 引入 NBI handle 与 scoped quiet 具备直接源码依据。

**Files:**
- Create: `netidsl/device/async_handle.py`
- Modify: `netidsl/host/context.py`
- Modify: `netidsl/device/primitives/rma.py`
- Modify: `netidsl/__init__.py`
- Test: `tests/unit/test_nbi_handle_and_quiet_scope.py`

**Step 1: Write the failing test**

```python
import netidsl as nl


def test_quiet_with_handle_only_waits_target_flow():
    nl.init(rank=0, nranks=3)
    src = nl.malloc(64)
    dst = nl.malloc(64)

    holder = {}

    @nl.kernel
    def k():
        h0 = nl.put_nbi(dst, src, 32, pe=1, engine="RDMA")
        _ = nl.put_nbi(dst, src, 32, pe=2, engine="RDMA")
        holder["h0"] = h0
        nl.quiet(handle=h0)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    polls = [op for op in ops if op.op_type == "OP_RDMA_POLL_CQ"]
    assert len(polls) == 1
    assert polls[0].params["pe"] == 1
    nl.finalize()
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_nbi_handle_and_quiet_scope.py -q`
Expected: FAIL, 当前 quiet 会按上下文粗粒度扫描并等待所有 RDMA PE。

**Step 3: Write minimal implementation**

```python
# netidsl/device/async_handle.py
from dataclasses import dataclass


@dataclass(frozen=True)
class AsyncHandle:
    handle_id: str
    engine: str
    pe: int
    qp_idx: int = 0
```

```python
# netidsl/host/context.py
class HostContext:
    ...
    def register_async(self, engine: str, pe: int, qp_idx: int = 0):
        hid = f"h{len(self.async_handles)}"
        h = AsyncHandle(handle_id=hid, engine=engine, pe=pe, qp_idx=qp_idx)
        self.async_handles[hid] = h
        return h
```

```python
# netidsl/device/primitives/rma.py
handle = host_ctx.register_async(normalized_engine, pe, qp_idx=0)
...
return handle
```

```python
# netidsl/device/primitives/rma.py::quiet
if handle is not None:
    targets = [handle]
elif pe is not None or engine is not None:
    targets = host_ctx.query_async(engine=engine, pe=pe)
else:
    targets = host_ctx.query_async()
```

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_nbi_handle_and_quiet_scope.py -q`
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/device/async_handle.py netidsl/host/context.py netidsl/device/primitives/rma.py netidsl/__init__.py tests/unit/test_nbi_handle_and_quiet_scope.py
git commit -m "feat: add async handle and scoped quiet completion semantics"
```

### Task 5: 细化 RDMA/SDMA 的 L3 硬件操作链（P0）

**Reference Evidence:** E9, E10, E12, E13, E14, E15

**Files:**
- Create: `netidsl/hardware/sdma_ops.py`
- Modify: `netidsl/hardware/rdma_ops.py`
- Modify: `netidsl/device/engines/sdma.py`
- Modify: `netidsl/device/engines/rdma.py`
- Test: `tests/unit/test_rdma_sdma_l3_detail.py`

**Step 1: Write the failing test**

```python
import netidsl as nl


def test_rdma_l3_contains_wqe_head_doorbell_poll():
    nl.init(rank=0, nranks=2)
    src = nl.malloc(128)
    dst = nl.malloc(128)

    @nl.kernel
    def k():
        nl.put_nbi(dst, src, 64, pe=1, engine="RDMA")
        nl.quiet()

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    types = [op.op_type for op in ops]
    assert "OP_RDMA_BUILD_WQE" in types
    assert "OP_RDMA_WRITE_HEAD" in types
    assert "OP_RDMA_RING_DOORBELL" in types
    assert "OP_RDMA_POLL_CQ" in types
    nl.finalize()
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_rdma_sdma_l3_detail.py -q`
Expected: FAIL, 当前 RDMA/SDMA L3 过粗, 只有 `POST_SEND/POLL_CQ` 或 `SDMA_POST_SEND`。

**Step 3: Write minimal implementation**

```python
# netidsl/hardware/rdma_ops.py
ctx.record_operation(Operation("OP_RDMA_BUILD_WQE", level="hardware", ...))
ctx.record_operation(Operation("OP_RDMA_POST_SEND", level="hardware", ...))
ctx.record_operation(Operation("OP_RDMA_RING_DOORBELL", level="hardware", ...))
ctx.record_operation(Operation("OP_RDMA_WRITE_HEAD", level="hardware", ...))
```

```python
# netidsl/hardware/sdma_ops.py
ctx.record_operation(Operation("OP_SDMA_PREPARE_SQE", level="hardware", ...))
ctx.record_operation(Operation("OP_SDMA_POST_SEND", level="hardware", ...))
ctx.record_operation(Operation("OP_SDMA_RING_DOORBELL", level="hardware", ...))
```

```python
# sdma quiet
ctx.record_operation(Operation("OP_SDMA_POLL_CQ", level="hardware", ...))
```

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_rdma_sdma_l3_detail.py -q`
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/hardware/sdma_ops.py netidsl/hardware/rdma_ops.py netidsl/device/engines/sdma.py netidsl/device/engines/rdma.py tests/unit/test_rdma_sdma_l3_detail.py
git commit -m "feat: refine rdma/sdma l3 decomposition with queue-level operations"
```

### Task 6: cross_rank_sync 默认改为真实等待（P0）

**Reference Evidence:** E11, E17

**Files:**
- Modify: `netidsl/device/primitives/sync.py`
- Modify: `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py`
- Test: `tests/unit/test_cross_rank_sync_wait_mode.py`

**Step 1: Write the failing test**

```python
import netidsl as nl


def test_cross_rank_sync_default_no_assume_fields():
    nl.init(rank=0, nranks=2)

    @nl.kernel
    def k():
        nl.cross_rank_sync(0x1000, rank_size=2, rank=0, count=1)

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    wait = next(op for op in ops if op.op_type == "OP_SIGNAL_WAIT_UNTIL")
    assert wait.params.get("assume_satisfied") is None
    assert wait.params.get("assume_source") is None
    nl.finalize()
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_cross_rank_sync_wait_mode.py -q`
Expected: FAIL, 当前 `cross_rank_sync` 默认 `assume_mode=True`。

**Step 3: Write minimal implementation**

```python
# netidsl/device/primitives/sync.py
def cross_rank_sync(..., assume_mode: bool = False, accept_next: bool = True) -> None:
    ...
    if assume_mode:
        signal_wait_until(..., assume_satisfied=True, assume_value=count, assume_spins=1, assume_source="cross_rank_sync")
    else:
        signal_wait_until(local_check, cmp, count)
```

并在需要快速示例的 example 中显式传 `assume_mode=True`。

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_cross_rank_sync_wait_mode.py -q`
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/device/primitives/sync.py examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py tests/unit/test_cross_rank_sync_wait_mode.py
git commit -m "fix: default cross-rank sync to real wait instead of assume mode"
```

### Task 7: simulator 支持新增 L3 操作映射（P1）

**Reference Evidence:** E12, E14

**Files:**
- Modify: `netidsl/simulator/op_mapper.py`
- Test: `tests/unit/test_simulator_op_mapper_l3_detail.py`

**Step 1: Write the failing test**

```python
from netidsl.core.operation import Operation
from netidsl.simulator.op_mapper import map_operation


def test_map_rdma_ring_db_to_rdma_lane():
    op = Operation("OP_RDMA_RING_DOORBELL", level="hardware", kernel_id="r0_k0_v0")
    op.rank = 0
    op.aiv_idx = 0
    op.params = {"pe": 1, "qp_idx": 0}
    ev = map_operation(op, seq=0)
    assert ev["engine"] == "RDMA"
    assert ev["lane_id"] == "r0.aiv0.rdma"
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_simulator_op_mapper_l3_detail.py -q`
Expected: FAIL, 新 L3 op 未在 `ENGINE_MAP` 注册。

**Step 3: Write minimal implementation**

```python
# netidsl/simulator/op_mapper.py
ENGINE_MAP.update(
    {
        "OP_RDMA_BUILD_WQE": "RDMA",
        "OP_RDMA_RING_DOORBELL": "RDMA",
        "OP_RDMA_WRITE_HEAD": "RDMA",
        "OP_SDMA_PREPARE_SQE": "SDMA",
        "OP_SDMA_RING_DOORBELL": "SDMA",
        "OP_SDMA_POLL_CQ": "SDMA",
    }
)
```

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_simulator_op_mapper_l3_detail.py -q`
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/simulator/op_mapper.py tests/unit/test_simulator_op_mapper_l3_detail.py
git commit -m "feat: map detailed rdma/sdma l3 ops into simulator lanes"
```

### Task 8: simulator 增加 queue/handle 依赖推导（P1）

**Reference Evidence:** E9, E10, E11, E13

**Files:**
- Modify: `netidsl/simulator/op_mapper.py`
- Modify: `netidsl/simulator/scheduler.py`
- Test: `tests/unit/test_simulator_queue_dependencies.py`

**Step 1: Write the failing test**

```python
from netidsl.simulator.op_mapper import infer_dependencies


def test_rdma_poll_depends_on_same_queue_ring_db():
    events = [
        {"event_id": "e0", "op_type": "OP_RDMA_RING_DOORBELL", "rank": 0, "aiv_idx": 0,
         "lane_id": "r0.aiv0.rdma", "engine": "RDMA", "params": {"pe": 1, "qp_idx": 0}, "deps": [], "runtime_deps": []},
        {"event_id": "e1", "op_type": "OP_RDMA_POLL_CQ", "rank": 0, "aiv_idx": 1,
         "lane_id": "r0.aiv1.rdma", "engine": "RDMA", "params": {"pe": 1, "qp_idx": 0}, "deps": [], "runtime_deps": []},
    ]
    out = infer_dependencies(events)
    assert "e0" in out[1]["runtime_deps"]
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_simulator_queue_dependencies.py -q`
Expected: FAIL, 当前 `infer_dependencies` 未识别新 queue 事件链。

**Step 3: Write minimal implementation**

```python
# netidsl/simulator/op_mapper.py
rdma_ring_by_queue = {}
...
if op_type == "OP_RDMA_RING_DOORBELL":
    qkey = (rank, int(params.get("pe", -1)), int(params.get("qp_idx", 0)))
    rdma_ring_by_queue[qkey] = event_id
elif op_type == "OP_RDMA_POLL_CQ":
    qkey = (rank, int(params.get("pe", -1)), int(params.get("qp_idx", 0)))
    ring = rdma_ring_by_queue.get(qkey)
    if ring:
        runtime_deps.add(ring)
```

必要时在 `scheduler.py` 保持 `runtime_deps` 与 `deps` 同等约束。

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_simulator_queue_dependencies.py -q`
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/simulator/op_mapper.py netidsl/simulator/scheduler.py tests/unit/test_simulator_queue_dependencies.py
git commit -m "feat: infer queue-level runtime dependencies for rdma/sdma completion"
```

### Task 9: 强化 trace 序列化类型保真（P2）

**Reference Evidence:** E5（复杂参数契约需要保持结构化信息）

**Files:**
- Modify: `netidsl/codegen/pb_serializer.py`
- Modify: `tests/unit/test_trace_serialization.py`

**Step 1: Write the failing test**

```python
from netidsl.codegen.pb_serializer import _encode_param, _decode_param


def test_encode_decode_dict_list_roundtrip():
    payload = {
        "resource_claims": [{"resource": "MTE2", "bytes": 128}],
        "team_members": [0, 1, 3],
    }
    encoded = _encode_param(payload)
    decoded = _decode_param(encoded)
    assert isinstance(decoded, dict)
    assert isinstance(decoded["resource_claims"], list)
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_trace_serialization.py::test_encode_decode_dict_list_roundtrip -q`
Expected: FAIL, 目前 dict/list 常被降级为 `repr` 字符串。

**Step 3: Write minimal implementation**

```python
# netidsl/codegen/pb_serializer.py
if isinstance(value, (dict, list)):
    return json.dumps({"t": "json", "v": value})
...
if t == "json":
    return v
```

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_trace_serialization.py -q`
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/codegen/pb_serializer.py tests/unit/test_trace_serialization.py
git commit -m "fix: preserve structured params in trace protobuf roundtrip"
```

### Task 10: 增加 L2/L3 一致性检查器与负例测试（P2）

**Reference Evidence:** E17, E18

**Files:**
- Create: `netidsl/tools/trace_contract.py`
- Modify: `netidsl/device/kernel.py`
- Test: `tests/unit/test_trace_contract_checker.py`
- Modify: `docs/knowledge/reference_modeling_gap_report.md`

**Step 1: Write the failing test**

```python
import pytest
from netidsl.core.operation import Operation
from netidsl.tools.trace_contract import validate_trace_contract


def test_checker_rejects_primitive_without_l3_children():
    primitive = Operation("OP_QUIET", level="primitive", kernel_id="r0_k0_v0", op_id="p0")
    ops = [primitive]
    with pytest.raises(ValueError, match="missing hardware children"):
        validate_trace_contract(ops)
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_trace_contract_checker.py -q`
Expected: FAIL, 当前不存在契约检查器。

**Step 3: Write minimal implementation**

```python
# netidsl/tools/trace_contract.py
def validate_trace_contract(ops):
    by_parent = {}
    for op in ops:
        if op.level == "hardware" and op.parent_op_id:
            by_parent.setdefault(op.parent_op_id, []).append(op)

    for op in ops:
        if op.level != "primitive" or not op.op_id:
            continue
        children = by_parent.get(op.op_id, [])
        if not children:
            raise ValueError(f"primitive {op.op_type} missing hardware children: {op.op_id}")
```

在 `KernelContext.ensure_l3_coverage()` 后调用检查器（仅开发模式或测试开关）。

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_trace_contract_checker.py -q`
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/tools/trace_contract.py netidsl/device/kernel.py tests/unit/test_trace_contract_checker.py docs/knowledge/reference_modeling_gap_report.md
git commit -m "feat: add l2-l3 trace contract checker and negative tests"
```

---

## Execution Write Plan（我将如何执行）

1. 基线校验:
   - 执行 M0 命令确认当前仓库基线状态。
   - 若存在与本计划无关失败, 先记录并与本计划改动隔离。
2. Phase A - 前端功能真实性（Task 1/3/4/5/6）:
   - 严格按 Task Dependency 顺序逐个完成。
   - 每完成一个 task 立即运行对应单测并 commit。
   - 每两个 task 执行一次小回归: `uv run pytest tests/unit/test_decomposition.py -q`。
3. Phase B - simulator 功能性（Task 7/8）:
   - 先完成 op_mapper 映射, 再加 queue/handle 依赖推导。
   - 每个 task 后执行其专属测试, 再做一次 `test_simulator_pipeline_pb.py` 冒烟。
4. Phase C - 健壮性（Task 9/10）:
   - 先修序列化保真, 再加契约检查器。
   - 收敛文档 ` docs/knowledge/reference_modeling_gap_report.md `, 保证结论与证据一致。
5. Final Gate:
   - 执行全量验证命令。
   - 汇总“任务 -> 证据 -> 测试 -> commit”四元对照表并交付。

## Risk & Rollback

- 风险 R1: L3 细化后 op 数量上升导致旧测试断言失效。
  - 回退策略: 仅调整断言粒度, 保持新增 op 名称不回退。
- 风险 R2: handle scoped quiet 与全局 quiet 语义冲突。
  - 回退策略: 保留 `quiet()` 全局行为, 仅对 `quiet(handle=...)` 引入 scoped 语义。
- 风险 R3: simulator 新依赖推导引入环。
  - 回退策略: 在 `infer_dependencies` 增加环检测失败即降级为仅 lane 内序。
- 风险 R4: trace 序列化变更影响兼容性。
  - 回退策略: 使用类型标签编码（`t=json`）并保留旧路径读取兼容。

## Final Verification Gate

完成全部任务后统一执行:

- `uv run pytest tests/unit -q`
- `uv run pytest tests/unit/test_simulator_pipeline_pb.py -q`
- `uv run pytest tests/unit/test_trace_serialization.py -q`

期望:
- 全部 PASS
- 新增测试覆盖 team/handle/rdma-sdma-l3/simulator-deps/contract-check。

## Notes for Scope Control

- 资源准备生命周期（device/grp/thread/stream/sq/cq）本阶段仅做“语义关联与约束”, 不做时延估算。
- 引擎策略采用“用户显式传参”, 前端不做 engine 支持性判断。
- simulator 不引入大规模性能模型重写, 只补功能正确性与依赖正确性。
- 若任务中出现与 ` references/shmem/src/device ` 证据冲突, 以证据为准回滚设计。
