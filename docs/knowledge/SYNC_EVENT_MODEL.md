# NetiDSL 同步事件模型基线（基于 SHMEM 与 AscendC）

本文定义 NetiDSL 前后端都必须遵守的 Ascend 原生执行范式。  
核心原则: 资源默认并发发射, 顺序只来自显式同步。

## 1. 事实来源（强制）

### 1.1 SHMEM 代码证据

1. MTE 搬运链路中 `MTE2_MTE3` 和 `MTE3_MTE2` 成对出现:
   - `references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:62`
   - `references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:67`
2. allgather 中 `MTE3_S -> S_MTE2 -> MTE3_MTE2` 的流水推进:
   - `references/shmem/examples/allgather/allgather_kernel.cpp:82`
   - `references/shmem/examples/allgather/allgather_kernel.cpp:88`
   - `references/shmem/examples/allgather/allgather_kernel.cpp:91`
3. dispatch+combine 中核内与跨核同步组合:
   - `references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:615`
   - `references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:661`
   - `references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:716`
   - `references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:792`
4. 跨 rank 软件同步链路:
   - `references/shmem/examples/dispatch_gmm_combine/include/sync_util.h:41`
   - `references/shmem/examples/dispatch_gmm_combine/include/sync_util.h:58`
   - `references/shmem/examples/dispatch_gmm_combine/include/sync_util.h:74`
5. AIC/AIV 路径中 HardEvent 和 PipeBarrier 的真实组合:
   - `references/shmem/examples/dispatch_gmm_combine/include/block_mmad_preload_fixpipe.h:120`
   - `references/shmem/examples/dispatch_gmm_combine/include/block_mmad_preload_fixpipe.h:191`
   - `references/shmem/examples/dispatch_gmm_combine/include/block_epilogue_pertoken_swiglu.h:204`
   - `references/shmem/examples/dispatch_gmm_combine/include/block_epilogue_pertoken_swiglu.h:219`

### 1.2 AscendC 官方 API 证据

1. 手册来源:
   - ` references/CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf `
2. `SetFlag/WaitFlag`:
   - 4.4.5.1.2.2, 文档页 1153-1154
3. `SetFlag/WaitFlag(ISASI)` 与 HardEvent 命名:
   - 4.4.5.1.3, 文档页 1154-1156
4. `PipeBarrier(ISASI)`:
   - 4.4.5.1.4, 文档页 1156-1157
5. `SyncAll`:
   - 4.4.5.2.3, 文档页 1164-1166
6. `CrossCoreSetFlag/CrossCoreWaitFlag`:
   - 4.4.5.2.4/4.4.5.2.5, 文档页 1167-1171

## 2. 执行范式（纠偏版）

1. 资源发射默认并发:
   - MTE1/MTE2/MTE3/AIV/AIC 是独立资源队列, 默认不互相“天然等待”。
2. 顺序必须显式同步:
   - `SetFlag/WaitFlag`, `PipeBarrier`, `CrossCore*`, `SyncAll`, `signal wait/test` 才能建立先后关系。
3. `SetFlag` 不是“阻塞指令”:
   - 它发布事件完成信号。
   - 真正阻塞的是 `WaitFlag`（等待 source->target 事件满足）。
4. `PipeBarrier<PIPE_X>` 约束的是指定 pipe:
   - `PIPE_ALL` 才是全 pipe 屏障。
5. 跨 rank 同步不是 HardEvent:
   - SHMEM 用 `gm_store + dcci + signal_wait` 做软件同步。

前后端边界:

1. DSL 前端:
   - 仅记录 SHMEM 对齐语义输入（资源事实 + 同步事件事实）。
2. simulator 后端:
   - 基于前端输入做阻塞/释放/排队/时延求解。
3. 后端策略不能反向定义前端 API 语义。

常见误区纠正:

1. `copyGM2UB` 对应 `MTE2`, 不是 `MTE3`。
2. 不能用“代码顺序”替代同步语义。
3. 不能用“阶段 token”替代 Ascend 同步原语。

## 3. 统一同步分类

1. HardEvent 同步: `SetFlag<event>(id)` + `WaitFlag<event>(id)`。
2. PIPE 屏障: `PipeBarrier<PIPE_*>`。
3. CrossCore 同步: `CrossCoreSetFlag/CrossCoreWaitFlag`。
4. SyncAll 同步: 同 rank 核间同步。
5. CrossRank 软件同步: `gm_store + dcci + signal_wait/test`。

## 4. 前端输入契约（最小充分）

### 4.1 HardEvent
1. `event_type`（如 `MTE2_MTE3`）。
2. `event_id`。
3. `issuer_rank`、`issuer_core`。

### 4.2 CrossCore
1. `channel`
2. `value`
3. `pipe`（set 侧）
4. `issuer_rank`、`issuer_core`

### 4.3 PipeBarrier
1. `pipe`
2. `issuer_rank`、`issuer_core`

### 4.4 SyncAll
1. `sync_group`
2. `issuer_rank`、`issuer_core`

### 4.5 CrossRank
1. `sig_owner_pe`
2. `sig_offset`（优先）或 `sig_addr`
3. `cmp`、`cmp_val`
4. `wait_kind`
5. `assume_*`（仅前端记录, 不改变后端阻塞求解）

## 5. 后端依赖求解规则

1. 构建同步键:
   - HardEvent key: `(rank, core, event_type, event_id)`
   - CrossCore key: `(rank, channel, value)`
   - Pipe key: `(rank, core, pipe, occurrence)`
   - SyncAll key: `(rank, sync_group, occurrence)`
   - CrossRank key: `(sig_owner_pe, sig_offset/sig_addr, cmp, cmp_val, epoch)`
2. 资源 lane 只负责互斥与吞吐, 不注入业务语义边。
3. Wait/Barrier 类事件是控制闸门, 后续同核事件必须等待闸门释放。
4. 缺失同步 token 时, 明确报 trace 语义缺失, 禁止自动补边猜测。

## 6. 对 NetiDSL 的直接影响

1. 废弃“阶段 token”依赖语义:
   - `compute_stage(..., deps=..., schedule_by_deps=...)` 已移除。
2. 废弃 claim 级“业务依赖”语义:
   - `resource_claim.depends_on/allow_overlap` 已移除。
3. 保留 `compute_stage` 的职责:
   - 仅描述资源占用与数据搬移事实。
   - 不隐式产生跨资源依赖。
4. 依赖全部来自显式同步原语, 与 SHMEM/Ascend 一致。
