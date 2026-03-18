# Signal Address Semantics Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 统一 NetiDSL signal 语义为“实际访问地址优先”，让 swimlane 直接展示真实 wait/set 目标地址，并让 simulator 不再依赖 `sig_vaddr` 推断。

**Architecture:** 保持 `signal_wait_until(sig_addr, cmp, cmp_val)` API 形状不变，但在前端记录层把 `sig_addr` 定义为实际被访问地址（peer_ptr 结果或本地地址）。同步记录 `sig_owner_pe` 与 `sig_offset`（owner 对称堆偏移）作为依赖匹配键。simulator 基于 `(sig_owner_pe, sig_offset)` 做 wait->store 关联，viewer 把 `sig_addr` 作为主展示地址，`sig_offset` 作为辅助解释字段。

**Tech Stack:** Python, pytest, NetiDSL trace pipeline (PB -> simulator -> swimlane JSON/HTML).

---

### Task 1: 定义新字段契约并先写失败测试

**Files:**
- Modify: `/Users/ytxing/workspace/netidsl/tests/unit/test_signal_operations.py`
- Modify: `/Users/ytxing/workspace/netidsl/tests/unit/test_simulator_op_mapper.py`
- Modify: `/Users/ytxing/workspace/netidsl/tests/unit/test_allgather_example_origin.py`

**Step 1: 写失败断言（signal 事件字段）**
- `OP_SIGNAL_SET/ADD/FETCH/WAIT_UNTIL/WAIT_CHECK` 断言:
- `sig_addr` = 实际访问地址（远端 wait 场景应为 `peer_ptr` 地址）。
- `sig_owner_pe` = flag owner。
- `sig_offset` = owner 对称堆偏移（`addr - p2p_heap_bases[owner]`）。
- 不再要求 `sig_addr` 表示本地统一 vaddr。

**Step 2: 写失败断言（simulator 依赖键）**
- 构造 `OP_GM_STORE` 与 `OP_SIGNAL_WAIT_CHECK`:
- 使用同一 `(sig_owner_pe, sig_offset)` 应建立依赖。
- 不同 `sig_offset` 不能建立依赖。

**Step 3: 运行测试确认失败**
- Run: `pytest /Users/ytxing/workspace/netidsl/tests/unit/test_signal_operations.py -q`
- Run: `pytest /Users/ytxing/workspace/netidsl/tests/unit/test_simulator_op_mapper.py -q`
- Run: `pytest /Users/ytxing/workspace/netidsl/tests/unit/test_allgather_example_origin.py -q`
- Expected: 至少 1 个失败，且失败点指向旧的 `sig_addr == vaddr` 假设。

**Step 4: Commit**
- `git add` 仅测试文件
- `git commit -m "test: define signal actual-address semantics"`

### Task 2: 重构 signal 前端记录语义（核心改动）

**Files:**
- Modify: `/Users/ytxing/workspace/netidsl/netidsl/device/primitives/signal.py`
- Optional Modify: `/Users/ytxing/workspace/netidsl/netidsl/hardware/address.py`

**Step 1: 引入统一解析函数**
- 新建 `_resolve_signal_meta(sig_addr, owner_pe)` 返回:
- `sig_addr_actual`（实际访问地址）
- `sig_owner_pe`
- `sig_offset`（若在 owner 对称堆内可算出，否则 `None`）
- `resolved_addr`（用于 gm_state 读写，通常等于 `sig_addr_actual`）

**Step 2: 写路径统一**
- `signal_set/signal_add`:
- `sig_addr` 写入 `sig_addr_actual`
- 保留 `sig_owner_pe`
- 新增 `sig_offset`
- `OP_GM_STORE/LOAD` 保持与 primitive 字段一致。

**Step 3: 读/等路径统一**
- `signal_fetch/signal_wait_until` 采用同一字段策略。
- wait 仅保留单条 `OP_SIGNAL_WAIT_CHECK` 记录（不展开轮询），但字段必须反映真实被轮询地址。

**Step 4: 运行单测**
- Run: `pytest /Users/ytxing/workspace/netidsl/tests/unit/test_signal_operations.py -q`
- Expected: PASS。

**Step 5: Commit**
- `git add /Users/ytxing/workspace/netidsl/netidsl/device/primitives/signal.py`
- `git commit -m "refactor: record signal actual address and offset"`

### Task 3: 改 simulator 依赖匹配键

**Files:**
- Modify: `/Users/ytxing/workspace/netidsl/netidsl/simulator/op_mapper.py`
- Modify: `/Users/ytxing/workspace/netidsl/tests/unit/test_simulator_op_mapper.py`

**Step 1: 定义 signal 匹配键函数**
- 新增内部函数（如 `_signal_dep_key(params)`）优先返回 `(sig_owner_pe, sig_offset)`。
- 对非对称地址场景（`sig_offset is None`）返回 `(sig_owner_pe, sig_addr)`，仅作为“非对称地址模型”键，不是兼容回退。

**Step 2: 替换三处键使用**
- `stores_by_signal_key` 收集键。
- `OP_SIGNAL_WAIT_CHECK` 依赖查找键。
- `_sync_scope_key` 中 `OP_SIGNAL_WAIT_CHECK` 分组键。

**Step 3: 运行单测**
- Run: `pytest /Users/ytxing/workspace/netidsl/tests/unit/test_simulator_op_mapper.py -q`
- Expected: PASS。

**Step 4: Commit**
- `git add /Users/ytxing/workspace/netidsl/netidsl/simulator/op_mapper.py /Users/ytxing/workspace/netidsl/tests/unit/test_simulator_op_mapper.py`
- `git commit -m "refactor: use signal owner+offset dependency key"`

### Task 4: 更新 allgather 示例断言与说明

**Files:**
- Modify: `/Users/ytxing/workspace/netidsl/tests/unit/test_allgather_example_origin.py`
- Optional Modify: `/Users/ytxing/workspace/netidsl/examples/collective/allgather/allgather.py`

**Step 1: 强化示例语义校验**
- wait 操作断言:
- `sig_addr` 命中远端地址窗口（例如 rank1 为 `0x1...`）。
- `sig_owner_pe` 与 `x` 一致。
- `sig_offset == core_rank_idx * SYNC_FLAG_INTERVAL`。

**Step 2: 运行示例测试**
- Run: `pytest /Users/ytxing/workspace/netidsl/tests/unit/test_allgather_example_origin.py -q`
- Expected: PASS。

**Step 3: Commit**
- `git add /Users/ytxing/workspace/netidsl/tests/unit/test_allgather_example_origin.py`
- `git commit -m "test: validate allgather signal address semantics"`

### Task 5: viewer 展示改为“真实地址主视图”

**Files:**
- Modify: `/Users/ytxing/workspace/netidsl/outputs/allgather_swimlane_viewer.html`

**Step 1: 事件详情字段排序**
- 对 signal 相关事件优先展示:
- `sig_addr`（label: Actual signal address）
- `sig_owner_pe`
- `sig_offset`
- 其次再展示 `cmp/cmp_val/spins/satisfied`。

**Step 2: Local->Remote 文案一致化**
- 保持 `R<rank> -> PE<remote>` 视图。
- signal wait 若 `remote_pe` 缺失，用 `sig_owner_pe` 显示 `flag-owner`。

**Step 3: JSON 视图保留**
- 不删原 JSON 切换，只调整 visual panel 的字段可读性。

**Step 4: 手工检查**
- 在 Safari 打开 `/Users/ytxing/workspace/netidsl/outputs/allgather_swimlane_viewer.html`，点击 signal wait/set 事件验证展示。

### Task 6: 全链路回归与产物刷新

**Files:**
- Output: `/Users/ytxing/workspace/netidsl/examples/collective/allgather/allgather.pb`
- Output: `/Users/ytxing/workspace/netidsl/outputs/allgather_swimlane.json`

**Step 1: 单元测试**
- Run: `pytest /Users/ytxing/workspace/netidsl/tests/unit -q`
- Expected: 全绿。

**Step 2: 重新生成 allgather trace**
- Run: `python /Users/ytxing/workspace/netidsl/examples/collective/allgather/allgather.py`

**Step 3: 重新生成 swimlane**
- Run: `python /Users/ytxing/workspace/netidsl/tools/pb_swimlane_sim.py --input /Users/ytxing/workspace/netidsl/examples/collective/allgather/allgather.pb --output /Users/ytxing/workspace/netidsl/outputs/allgather_swimlane.json`

**Step 4: spot check**
- 检查 `OP_SIGNAL_WAIT_CHECK`:
- `sig_addr` 是否为目标 rank 地址前缀（非本地 vaddr）。
- `deps` 是否连接到同 `(sig_owner_pe, sig_offset)` 的 `OP_GM_STORE`。

**Step 5: Commit**
- `git add` 本次修改文件
- `git commit -m "feat: align signal address semantics with shmem access model"`

### Task 7: 文档同步

**Files:**
- Modify: `/Users/ytxing/workspace/netidsl/docs/plans/2026-02-15-pb-swimlane-simulator.md`（状态更新）
- Optional Modify: `/Users/ytxing/workspace/netidsl/README.md`

**Step 1: 更新术语**
- 明确:
- `sig_addr` = 实际访问地址
- `sig_owner_pe + sig_offset` = signal 语义键
- `sig_vaddr` 不再作为主契约字段

**Step 2: 记录已完成项**
- 标注 allgather + simulator 地址语义“已实现”。

**Step 3: Commit**
- `git add` 文档文件
- `git commit -m "docs: document signal address contract for simulator"`

