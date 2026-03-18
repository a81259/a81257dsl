# SHMEM/Ascend 同步语义重构 Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 基于 SHMEM 实现与 AscendC 手册, 重写 NetiDSL 的同步输入与后端依赖求解, 使资源间依赖只通过显式同步事件表达。

**Architecture:** 前端只输出“资源事件 + 同步事件 + 同步键”, 后端采用 token 驱动求解阻塞关系。`MTE/AIV/AIC` 资源本身只承担互斥排队, 不承担跨资源语义依赖。跨核与跨 rank 同步统一为同一套 sync-key 机制, 支持 HardEvent、PipeBarrier、CrossCore、SyncAll 与 software signal wait。

**Tech Stack:** Python 3.8+, pytest, NetiDSL trace/pb/simulator pipeline。

---

### Task 1: 先锁定行为契约（测试先行）

**Files:**
- Create: `tests/unit/test_sync_event_contract.py`
- Create: `tests/unit/test_sync_dependency_solver.py`
- Modify: `tests/unit/test_dispatch_combine_shmem_aligned_trace.py`

**Step 1: 写失败测试 - 同步事件字段完整性**

断言以下硬件事件都带关键字段:
1. `OP_SET_FLAG/OP_WAIT_FLAG`: `event_type/event_id`
2. `OP_ASCENDC_CROSS_CORE_SET_FLAG/WAIT_FLAG`: `channel/value`
3. `OP_PIPE_BARRIER`: `pipe`
4. `OP_ASCENDC_SYNCALL`: `sync_group` 或可还原参与域字段
5. `OP_SIGNAL_WAIT_CHECK`: `sig_owner_pe + (sig_offset 或 sig_addr) + cmp/cmp_val`

**Step 2: 写失败测试 - 依赖必须经同步事件**

断言:
1. 不允许 `MTE2` 事件直接依赖 `MTE3` 事件（无同步事件中介）。
2. 允许链路形式: `producer -> OP_SET_FLAG -> OP_WAIT_FLAG -> consumer`。
3. `SyncAll/CrossCore/PipeBarrier` 必须形成真实阻塞边。

**Step 3: 运行测试确认失败**

Run: `uv run pytest tests/unit/test_sync_event_contract.py tests/unit/test_sync_dependency_solver.py -q`  
Expected: FAIL（字段缺失或出现直接跨资源依赖）。

**Step 4: Commit**

```bash
git add tests/unit/test_sync_event_contract.py tests/unit/test_sync_dependency_solver.py tests/unit/test_dispatch_combine_shmem_aligned_trace.py
git commit -m "test: define shmem-ascend sync contract for frontend and simulator"
```

### Task 2: 建立统一同步键模型（前后端共用）

**Files:**
- Create: `netidsl/simulator/sync_keys.py`
- Modify: `netidsl/simulator/op_mapper.py`
- Modify: `netidsl/device/primitives/sync.py`
- Modify: `netidsl/hardware/events.py`

**Step 1: 定义 sync-key 生成函数**

统一定义:
1. HardEvent key: `(rank, core, event_type, event_id)`
2. CrossCore key: `(rank, channel, value)`
3. PipeBarrier key: `(rank, core, pipe, occurrence)`
4. SyncAll key: `(rank, sync_group, occurrence)`
5. SignalWait key: `(sig_owner_pe, sig_offset_or_addr, cmp, cmp_val, epoch)`

**Step 2: 前端产出标准字段**

确保各同步原语写入最小充分字段, 并与 `sync_keys.py` 对齐。

**Step 3: 运行单测**

Run: `uv run pytest tests/unit/test_sync_event_contract.py -q`  
Expected: PASS。

**Step 4: Commit**

```bash
git add netidsl/simulator/sync_keys.py netidsl/simulator/op_mapper.py netidsl/device/primitives/sync.py netidsl/hardware/events.py
git commit -m "feat: add unified sync key model across frontend and simulator"
```

### Task 3: 重写 compute_stage 的依赖表达

**Files:**
- Modify: `netidsl/device/primitives/compute_trace.py`
- Modify: `tests/unit/test_compute_trace_primitives.py`
- Modify: `tests/unit/test_l3_placeholder_naming.py`

**Step 1: 移除 claim 之间直接业务依赖**

规则:
1. claim 之间仅通过显式同步事件连接。
2. 若 claim 并行, 不插入同步边。
3. 若 claim 串行, 生成对应 `SetFlag/WaitFlag` 对。

**Step 2: 规范事件类型来源**

事件类型只允许:
1. AscendC/SHMEM 可见 HardEvent（优先）
2. 显式占位 `SYNC_*`（仅在无对应 HardEvent 时, 且必须带 `reason`）

**Step 3: 运行单测**

Run: `uv run pytest tests/unit/test_compute_trace_primitives.py tests/unit/test_l3_placeholder_naming.py -q`  
Expected: PASS。

**Step 4: Commit**

```bash
git add netidsl/device/primitives/compute_trace.py tests/unit/test_compute_trace_primitives.py tests/unit/test_l3_placeholder_naming.py
git commit -m "refactor: enforce sync-event mediated dependencies in compute_stage"
```

### Task 4: 重写后端依赖求解器（token 驱动）

**Files:**
- Modify: `netidsl/simulator/op_mapper.py`
- Modify: `netidsl/simulator/scheduler.py`
- Create: `netidsl/simulator/sync_solver.py`
- Modify: `tests/unit/test_simulator_op_mapper.py`
- Modify: `tests/unit/test_sync_dependency_solver.py`

**Step 1: 实现 sync token 发布/消费**

1. `SET` 事件发布 token。
2. `WAIT` 事件消费 token, 未满足则阻塞。
3. `CrossCore/SyncAll/PipeBarrier` 按各自 key 管理 occurrence。

**Step 2: 禁止隐式跨资源补边**

1. 去掉或限制 `last_in_aiv` 这类可能制造跨资源语义边的逻辑。
2. 同资源串行仍保留（lane 互斥）。

**Step 3: 缺失同步信息时显式报错**

1. 输出 `missing_sync_token` 诊断信息。
2. 单测覆盖错误路径。

**Step 4: 运行单测**

Run: `uv run pytest tests/unit/test_simulator_op_mapper.py tests/unit/test_sync_dependency_solver.py -q`  
Expected: PASS。

**Step 5: Commit**

```bash
git add netidsl/simulator/op_mapper.py netidsl/simulator/scheduler.py netidsl/simulator/sync_solver.py tests/unit/test_simulator_op_mapper.py tests/unit/test_sync_dependency_solver.py
git commit -m "refactor: rebuild simulator sync dependency solver with explicit tokens"
```

### Task 5: CrossRank 软件同步按 SHMEM 语义收敛

**Files:**
- Modify: `netidsl/device/primitives/signal.py`
- Modify: `netidsl/device/primitives/memory_scalar.py`
- Modify: `tests/unit/test_signal_operations.py`
- Create: `tests/unit/test_cross_rank_sync_semantics.py`

**Step 1: 固化 software wait 输入**

确保 `OP_SIGNAL_WAIT_CHECK` 总是携带:
1. `sig_owner_pe`
2. `sig_offset`（推荐）或 `sig_addr`
3. `cmp/cmp_val`
4. `wait_kind`

**Step 2: 对齐 SHMEM 的 cache 可见性动作**

在必要路径记录 `OP_CACHE_LINE_INVALIDATE`/`OP_CACHE_FLUSH`。

**Step 3: 运行单测**

Run: `uv run pytest tests/unit/test_signal_operations.py tests/unit/test_cross_rank_sync_semantics.py -q`  
Expected: PASS。

**Step 4: Commit**

```bash
git add netidsl/device/primitives/signal.py netidsl/device/primitives/memory_scalar.py tests/unit/test_signal_operations.py tests/unit/test_cross_rank_sync_semantics.py
git commit -m "feat: align cross-rank software sync trace with shmem semantics"
```

### Task 6: 用例回归与泳道验证

**Files:**
- Modify: `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py`
- Modify: `examples/collective/dispatch_combine_shmem/README.md`
- Modify: `tools/swimlane_viewer.html`（若新字段需要显示）

**Step 1: 让 dispatch+combine 用例输出完整同步键**

补齐:
1. HardEvent
2. CrossCore channel/value
3. PipeBarrier pipe
4. SyncAll 参与域
5. CrossRank wait 的 signal 键

**Step 2: 生成 PB/JSON 并人工核对**

Run:
1. `uv run python examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py`
2. `uv run python tools/pb_swimlane_sim.py --input outputs/dispatch_combine_shmem.pb --output outputs/dispatch_combine_shmem_swimlane.json`

Expected:
1. 不存在“跨资源直接依赖箭头”。
2. 依赖边均可追溯到同步事件。

**Step 3: Commit**

```bash
git add examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py examples/collective/dispatch_combine_shmem/README.md tools/swimlane_viewer.html
git commit -m "feat: emit and visualize explicit sync dependencies for dispatch+combine"
```

### Task 7: 全量验证与文档收口

**Files:**
- Modify: `docs/knowledge/SYNC_EVENT_MODEL.md`
- Modify: `docs/knowledge/shmem_alignment_index.md`
- Modify: `docs/handbook/sections/03_primitives_and_trace.md`

**Step 1: 跑全量单测**

Run: `uv run pytest tests/unit -q`  
Expected: PASS。

**Step 2: 核对示例输出**

1. `outputs/dispatch_combine_shmem_swimlane.json`
2. `outputs/allgather_swimlane.json`

检查点:
1. 同步边可解释。
2. `PipeBarrier/SyncAll/CrossCore` 可见且生效。
3. `signal wait` 的 key 可反查对应 set/store。

**Step 3: Commit**

```bash
git add docs/knowledge/SYNC_EVENT_MODEL.md docs/knowledge/shmem_alignment_index.md docs/handbook/sections/03_primitives_and_trace.md
git commit -m "docs: finalize shmem-ascend sync model and simulator contract"
```

---

## DoD（完成定义）

1. 资源间依赖全部经同步事件表达。
2. 前端 trace 对五类同步（HardEvent/PIPE/CrossCore/SyncAll/CrossRank）信息完整。
3. 后端无“自动猜边”导致的跨资源依赖。
4. dispatch+combine 与 allgather 泳道图可解释, 且同步阻塞行为符合 SHMEM 代码证据。
5. `uv run pytest tests/unit -q` 全通过。

