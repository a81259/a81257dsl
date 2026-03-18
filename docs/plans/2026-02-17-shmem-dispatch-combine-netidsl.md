# SHMEM Dispatch+Combine NetiDSL 对齐实现计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 基于 SHMEM `dispatch_gmm_combine` 用例，提供一个 NetiDSL 对齐版本，重点覆盖同步链路、流水并行、多核协作、量化后通信流量变化、通信搬移行为；计算细节仅做语义级建模（kernel/primitive），不做 L3 硬件细化。

**Architecture:** 采用“通信事实 + 计算语义占位”的双层建模。通信行为严格复用现有 NetiDSL 原语（`get/put/quiet/peer_ptr/signal/cross_core`），并补齐 `assume` 驱动的 wait/check 语义以避免前端伪读真实值；计算行为通过 primitive 级语义事件建模（不追求 L3）。示例采用单文件可运行入口，并提供与 SHMEM 关键阶段一一对应的 trace 标签。

**Tech Stack:** Python 3.8+, NetiDSL primitives, pytest, PB/CSV/JSON trace pipeline.

---

## 0. SHMEM 行为对齐清单（目标语义）

参考源码：
- `references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h`
- `references/shmem/examples/dispatch_gmm_combine/include/sync_util.h`

必须保留的行为：
1. `Dispatch -> GMM1/GMM2 -> Combine` 三阶段协同语义。
2. `aclshmem_ptr` 风格远端地址解析（NetiDSL 对应 `peer_ptr`）。
3. Cross-core 节拍：`CrossCoreSetFlag/CrossCoreWaitFlag` 组级推进。
4. Cross-rank 同步：`gm_store + dcci + signal_wait` 的屏障链（`CrossRankSync` 风格）。
5. 通信量区分：量化数据（INT8）+ scale（float）的实际搬移流量。
6. group/ep/core 维度元信息可追溯（便于泳道/统计）。
7. 计算单元资源占用语义：AIC/AIV 在阶段内对 MTE/PIPE 等共享资源的占用声明。
8. MTE 搬运语义完整性：MTE1（GM<->L1/L0 preload）、MTE2（GM->UB/与 V 协同）、MTE3（UB->GM/与 V 协同）都要可追溯。

明确 out-of-scope：
1. `BlockMmad`/Epilogue 计算与 tiling 细节。
2. AIC 指令级建模与 L3 硬件流水细化。
3. 数值正确性（仅追踪行为，不校验算子结果值）。

### 0.1 MTE1/MTE2/MTE3 资源占用语义矩阵

| 阶段 | 计算单元 | SHMEM 证据 | NetiDSL 前端记录目标 | 后端仿真用途 |
|---|---|---|---|---|
| Dispatch 通信搬移 | AIV | `references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:627`, `references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:641` 的 `MTE3_MTE2/MTE2_MTE3` copy 链 | `compute_stage` + `resource_claims` 记录 `MTE2/MTE3`、方向 `GM->UB/UB->GM`、`actual_bytes` | 建模 AIV 通信通路与 MTE2/3 占用冲突 |
| GMM preload | AIC | `references/shmem/examples/dispatch_gmm_combine/include/block_mmad_preload_async_fixpipe_quant.h:166`, `references/shmem/examples/dispatch_gmm_combine/include/block_mmad_preload_async_fixpipe_quant.h:218` 的 `MTE1_MTE2/MTE2_MTE1` | `compute_stage` 记录 `MTE1` 主占用, 并标注与 `MTE2` 的协同事件 | 建模 AIC 预取与通信阶段并发时的共享资源争用 |
| GMM 内部流水 | AIC | `references/shmem/examples/dispatch_gmm_combine/include/block_mmad_preload_async_fixpipe_quant.h:404`, `references/shmem/examples/dispatch_gmm_combine/include/block_mmad_preload_async_fixpipe_quant.h:409` 的 `MTE1_M` | `compute_stage` 记录 `MTE1` 与计算流水交互占用 | 后端估算 AIC pipeline 与 MTE1 竞争 |
| GMM epilogue/量化出数 | AIC | `references/shmem/examples/dispatch_gmm_combine/include/block_epilogue_pertoken_row.h:100`, `references/shmem/examples/dispatch_gmm_combine/include/block_epilogue_pertoken_row.h:170` 的 `V_MTE2/V_MTE3` | `compute_stage` 记录 `MTE2/MTE3` + `PIPE_V/FIX` 协同占用 | 量化后流量与尾部搬运时延估计 |
| Combine 回收 | AIV | `references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:773` 及其 cross-core wait/通信循环 | `compute_stage` 记录 combine 阶段 `MTE3` 读远端/写本端及依赖 | 建模 combine 与其他阶段共享链路竞争 |

约束：
1. 前端不做 cycle 级调度, 只记录“谁在何阶段声明占用哪些资源、数据量多少、依赖谁”。
2. 后端 simulator 负责把上述声明转换为排队、冲突、延迟。

---

## 1. NetiDSL 现状与差距矩阵

### 已具备能力（可直接复用）
1. 远端地址解析：`peer_ptr`。
2. 通信原语：`put_nbi/get_nbi/quiet`。
3. 同步原语：`sync_all/cross_core_set_flag/cross_core_wait_flag/signal_wait_until`。
4. 内存可见性动作：`gm_store/gm_load/cache_line_invalidate`。
5. 可插入语义事件：可直接记录 `Operation(level='primitive')`。

### 必须补充能力（本计划实施）
1. **assume 语义输入**：wait/check/load 类接口需支持显式 assume，避免前端“猜值读内存”。
2. **CrossRankSync helper**：封装 SHMEM 风格屏障链，减少示例中重复样板。
3. **通信流量双字段**：记录 `logical_bytes`（未量化视角）与 `actual_bytes`（量化后真实搬移）。
4. **阶段标签契约**：统一 phase/group/ep/core 元数据键，便于 trace 分析。
5. **计算资源声明 primitive**：记录 AIC/AIV 在阶段内对共享资源的占用，用于后端争用建模输入。
6. **MTE 明细必填**：`resource_claims` 必须能区分 `MTE1/MTE2/MTE3`，不能只写泛化 `MTE`。

### 先不补（可接受）
1. AIC/AIV 真并发执行器。
2. 多 rank 实时共享内存态（当前 trace 驱动即可）。
3. GMM 算子级 compute 还原。

---

### Task 1: 定义行为契约与失败测试（TDD 起点）

**Files:**
- Create: `tests/unit/test_assume_wait_semantics.py`
- Create: `tests/unit/test_dispatch_combine_shmem_aligned_trace.py`

**Step 1: 写 assume 语义失败测试**
- 覆盖 `signal_wait_until`：无 assume 时应显式失败（或走严格模式报错）。
- 覆盖 `signal_wait_until`：有 assume 时，`OP_SIGNAL_WAIT_CHECK` 必须记录 `assume_*` 字段并可追溯。

**Step 2: 写 dispatch+combine 行为测试**
- 断言 trace 中存在阶段：`dispatch/gmm1/gmm2/combine/cross_rank_sync`。
- 断言存在通信双字段：`logical_bytes > actual_bytes`（量化带宽下降）。
- 断言存在 cross-core set/wait 与 cross-rank wait 链。
- 断言存在 `MTE1/MTE2/MTE3` 资源声明事件（至少各出现一次）。

**Step 3: 运行测试确认失败**
- Run: `pytest tests/unit/test_assume_wait_semantics.py -q`
- Run: `pytest tests/unit/test_dispatch_combine_shmem_aligned_trace.py -q`
- Expected: 至少 1 个失败，指向缺失的 assume/trace 字段。

**Step 4: Commit**
- `git add tests/unit/test_assume_wait_semantics.py tests/unit/test_dispatch_combine_shmem_aligned_trace.py`
- `git commit -m "test: define shmem-aligned dispatch/combine trace contract"`

### Task 2: 补齐 wait/check 的 assume 能力

**Files:**
- Modify: `netidsl/device/primitives/signal.py`
- Modify: `netidsl/device/primitives/wait_test.py`
- Optional Modify: `netidsl/device/primitives/memory_scalar.py`
- Modify: `netidsl/__init__.py`

**Step 1: 扩展 API 入参**
- `signal_wait_until(..., assume_satisfied=None, assume_value=None, assume_spins=None, assume_source="user")`
- `wait_until/test/...` 系列同步支持 `assume_*`（优先覆盖 dispatch/combine 会用到的接口）。

**Step 2: 行为规则**
- 若传入 assume，则不再依赖 `gm_state.read_pointer` 作为语义真值来源。
- 统一在 `*_CHECK` 记录：`assume_satisfied/assume_value/assume_spins/assume_source`。
- 严格模式下无 assume 直接报错；宽松模式可保留当前行为（可选开关）。

**Step 3: 保持可追溯字段**
- `sig_addr/sig_owner_pe/sig_offset` 保持现有契约。
- 将 assume 字段写入 primitive 与 hardware check（至少 hardware check）。

**Step 4: 运行测试**
- Run: `pytest tests/unit/test_signal_operations.py tests/unit/test_assume_wait_semantics.py -q`
- Expected: PASS。

**Step 5: Commit**
- `git add netidsl/device/primitives/signal.py netidsl/device/primitives/wait_test.py netidsl/device/primitives/memory_scalar.py netidsl/__init__.py`
- `git commit -m "feat: add explicit assume semantics for wait/check primitives"`

### Task 3: 实现 SHMEM 风格 CrossRankSync helper

**Files:**
- Create: `netidsl/device/primitives/dispatch_combine_sync.py`
- Modify: `netidsl/device/primitives/__init__.py`
- Modify: `netidsl/device/__init__.py`
- Modify: `netidsl/__init__.py`

**Step 1: 新增 helper 原语接口**
- `cross_rank_sync(symmetric_base, rank_size, rank, count, *, assume_mode=True, accept_next=True)`
- 内部行为链：`gm_store(remote) -> cache_line_invalidate(remote) -> signal_wait_until(local_check, ...)`。

**Step 2: 对齐 SHMEM barrier 语义**
- `accept_next=True` 时支持 `cmp` 和 `cmp+1` 等价放行（对应 `sync_util.h` 的容错逻辑）。
- 记录 `phase='cross_rank_sync'`、`peer`、`count`、`accept_next`。

**Step 3: 添加单测**
- Create: `tests/unit/test_dispatch_combine_sync_primitives.py`
- 覆盖 2-rank/4-rank 元数据与 op 顺序断言。

**Step 4: 运行测试**
- Run: `pytest tests/unit/test_dispatch_combine_sync_primitives.py -q`
- Expected: PASS。

**Step 5: Commit**
- `git add netidsl/device/primitives/dispatch_combine_sync.py netidsl/device/primitives/__init__.py netidsl/device/__init__.py netidsl/__init__.py tests/unit/test_dispatch_combine_sync_primitives.py`
- `git commit -m "feat: add shmem-style cross-rank sync helper primitives"`

### Task 4: 新增计算资源声明原语（AIC/AIV 语义层）

**Files:**
- Create: `netidsl/device/primitives/compute_trace.py`
- Modify: `netidsl/device/primitives/__init__.py`
- Modify: `netidsl/device/__init__.py`
- Modify: `netidsl/__init__.py`
- Create: `tests/unit/test_compute_trace_primitives.py`

**Step 1: 新增 primitive 接口**
- `compute_stage(name, unit, stage_id, group_idx, resource_claims, deps=None, metrics=None)`
- `resource_claims` 结构示例：
  - `{"resource": "MTE1", "engine": "MTE1", "direction": "GM->L1", "bytes": 262144, "scope": "rank", "phase": "gmm1", "evidence": "MTE1_MTE2"}`
  - `{"resource": "MTE2", "engine": "MTE2", "direction": "GM->UB", "bytes": 65536, "scope": "core_group", "phase": "dispatch", "evidence": "MTE3_MTE2"}`
  - `{"resource": "MTE3", "engine": "MTE3", "direction": "UB->GM", "bytes": 65536, "scope": "core_group", "phase": "dispatch", "evidence": "MTE2_MTE3"}`
  - `{"resource": "PIPE_FIX", "engine": "FIX", "direction": "none", "bytes": 0, "scope": "core", "phase": "gmm2"}`

`resource_claims` 字段规范（必须）：
1. `resource`: 资源名, 至少覆盖 `MTE1/MTE2/MTE3`。
2. `engine`: 执行单元名, 与资源可同名但不可缺失。
3. `direction`: 传输方向, 例如 `GM->L1/GM->UB/UB->GM/L1->L0/L0->L1`。
4. `bytes`: 本次声明对应字节量, 无数据搬运可填 `0`。
5. `scope`: 影响域, `core/core_group/rank/cross_rank`。
6. `phase`: 阶段名, 与主 phase 标签一致。
7. `evidence`: 对齐 SHMEM HardEvent 或语义标签, 便于核对来源。

**Step 2: 并行争用表达规则**
- 同一 `stage_id/group_idx` 下，AIC 与 AIV 各自记录 `compute_stage`。
- 若要表达“同时占用”，两者不建立前后依赖，仅通过同阶段标签并列出现。
- 若要表达“先后占用”，通过 `deps` 显式串联。

**Step 3: 添加单测**
- 断言 `compute_stage` 事件字段完整（`unit/resource_claims/stage_id/group_idx`）。
- 断言 AIC/AIV 双记录可并列存在。
- 断言 `resource_claims` 覆盖 `MTE1/MTE2/MTE3` 且字段 `direction/bytes/scope` 完整。

**Step 4: 运行测试**
- Run: `pytest tests/unit/test_compute_trace_primitives.py -q`
- Expected: PASS。

**Step 5: Commit**
- `git add netidsl/device/primitives/compute_trace.py netidsl/device/primitives/__init__.py netidsl/device/__init__.py netidsl/__init__.py tests/unit/test_compute_trace_primitives.py`
- `git commit -m "feat: add compute-stage resource claim primitives for contention modeling"`

### Task 5: 新建 SHMEM 对齐版 dispatch+combine 示例

**Files:**
- Create: `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py`
- Create: `examples/collective/dispatch_combine_shmem/README.md`

**Step 1: 建立阶段函数**
- `dispatch_phase(...)`
- `gmm1_phase(...)`（语义占位 + `compute_stage(unit="AIC")`）
- `gmm2_phase(...)`（语义占位 + `compute_stage(unit="AIC")`）
- `combine_phase(...)`

**Step 2: 通信与流量建模**
- 每次通信记录：
  - `logical_bytes`（按 FP16/原始矩阵口径）
  - `actual_bytes`（INT8 + scale 等实际搬移）
  - `quant_mode`、`scale_bytes`
- 数据搬移仍由 `get_nbi/put_nbi/quiet` 驱动。

**Step 3: 多核协作与流水标记**
- 使用 `sync_all` + `cross_core_set_flag/wait_flag` 按 group 推进。
- 用 `phase/group_idx/dst_ep/core_role` 元数据标注依赖关系。
- 在 dispatch/combine 侧补充 `compute_stage(unit="AIV")`，声明 `MTE2/MTE3` 占用与通信字节。
- 在 gmm1/gmm2 侧补充 `compute_stage(unit="AIC")`，声明 `MTE1` 主占用及与 `MTE2/MTE3` 的协同占用。

**Step 4: 跨 rank 屏障**
- 统一调用 Task 3 的 `cross_rank_sync` helper。
- `signal_wait_until` 使用 assume 参数，避免前端伪读值。

**Step 5: 输出与示例命令**
- 支持 `nl.generate("examples/collective/dispatch_combine_shmem/dispatch_combine_shmem")`。
- README 给出最小可运行命令和字段说明。

**Step 6: Commit**
- `git add examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py examples/collective/dispatch_combine_shmem/README.md`
- `git commit -m "feat: add shmem-aligned dispatch+combine netidsl example"`

### Task 6: 增加集成测试与回归

**Files:**
- Create: `tests/unit/test_dispatch_combine_shmem_aligned_trace.py`
- Optional Modify: `tests/unit/test_simulator_contract.py`（若需固定字段契约）

**Step 1: 断言关键行为存在**
- `dispatch/gmm1/gmm2/combine/cross_rank_sync` 阶段 op 存在。
- cross-core 与 cross-rank 同步 op 存在。
- 每组通信都有 `logical_bytes/actual_bytes` 字段。
- 计算资源声明存在：AIC/AIV `compute_stage` 事件及 `resource_claims` 字段。
- `resource_claims` 中可检索到 `MTE1/MTE2/MTE3` 三类声明。

**Step 2: 断言量化流量下降**
- 至少一个 group 满足 `actual_bytes < logical_bytes`。

**Step 3: 断言 assume 可追溯**
- `OP_SIGNAL_WAIT_CHECK` 包含 `assume_*` 字段。

**Step 4: 跑全量测试**
- Run: `pytest tests/unit -q`
- Expected: 全部通过。

**Step 5: Commit**
- `git add tests/unit/test_dispatch_combine_shmem_aligned_trace.py`
- `git commit -m "test: verify shmem-aligned dispatch+combine trace semantics"`

### Task 7: 文档与对齐说明

**Files:**
- Modify: `docs/NETIDSL_FULL_GUIDE.md`
- Modify: `docs/handbook/sections/03_primitives_and_trace.md`
- Create: `docs/knowledge/dispatch_combine_shmem_alignment.md`

**Step 1: 记录映射表**
- `aclshmem_ptr -> peer_ptr`
- `gm_signal_wait_until_eq_for_barrier -> signal_wait_until + assume`
- `CrossRankSync -> cross_rank_sync helper`

**Step 2: 写清楚边界**
- 计算建模仅到 primitive 语义层。
- 不保证数值正确性与硬件周期级一致。

**Step 3: Commit**
- `git add docs/NETIDSL_FULL_GUIDE.md docs/handbook/sections/03_primitives_and_trace.md docs/knowledge/dispatch_combine_shmem_alignment.md`
- `git commit -m "docs: add shmem dispatch+combine alignment guide"`

---

## 2. 预计补充工作量（功能缺口）

1. **必须新增 API/语义**：assume wait/check（中等改动，影响 signal/wait 测试与调用）。
2. **必须新增 helper**：CrossRankSync 语义封装（中等改动，新增模块+测试）。
3. **必须新增 primitive**：AIC/AIV 计算资源声明事件（中等改动，新增接口与字段契约）。
4. **必须新增字段约束**：`resource_claims` 的 MTE1/2/3 明细与 `direction/bytes/scope/evidence`（中等改动，影响示例与测试）。
5. **示例重写**：新增 SHMEM 对齐版示例（中等偏大改动，主要是阶段组织与元数据）。
6. **可暂缓能力**：真实多 rank 并发执行器、AIC/AIV 真实并行调度（较大改动，建议后续独立课题）。

---

## 3. 验收标准（Definition of Done）

1. 能运行 SHMEM 对齐版 NetiDSL 示例并生成 trace。
2. trace 可明确区分 `dispatch/gmm1/gmm2/combine/cross_rank_sync` 阶段。
3. 同步链完整可追溯：cross-core + cross-rank + signal wait。
4. 通信记录可见量化收益：`actual_bytes < logical_bytes`。
5. 计算记录可用于后端争用建模：AIC/AIV `compute_stage` + `resource_claims` 字段完整。
6. `resource_claims` 至少覆盖一次 `MTE1/MTE2/MTE3`，且每条包含 `direction/bytes/scope`。
7. `pytest tests/unit -q` 全通过。
