# NetiDSL 原语语义基线（SHMEM 对齐）

> 状态更新（2026-02-18）:
> 本文是 NetiDSL 前端 DSL 原语语义基线文档。
> 目标是回答“用户在前端应该如何表达通信/同步/资源事实”。
> 后端调度和时延求解不在本文定义范围内。

## 1. 事实来源与优先级

1. 第一优先级:
   - ` references/CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf `
2. 第二优先级:
   - ` references/shmem/src/device `
   - ` references/shmem/examples `
3. 第三优先级:
   - 本仓库其他知识文档

## 2. Ascend 原生约束（前端必须对齐）

依据手册:

1. 2.2.2 抽象硬件架构（PDF 文档页 19-20）
   - Scalar/Vector/Cube/DMA 并行协作。
   - 资源队列默认异步并行。
2. 2.2.4 编程范式（PDF 文档页 24, 59）
   - 流水任务组织（例如 CopyIn/Compute/CopyOut）。
3. 4.4.5.1/4.4.5.2（PDF 文档页 1153-1171）
   - 顺序必须由显式同步指令表达:
     - `SetFlag/WaitFlag`
     - `PipeBarrier`
     - `SyncAll`
     - `CrossCoreSetFlag/CrossCoreWaitFlag`

结论:

1. 默认并发发射。
2. 显式同步建依赖。
3. 不能用“代码先后顺序”替代同步语义。

## 3. NetiDSL 原语分组（前端视角）

### 3.1 RMA 原语

1. `put/put_nbi/putmem_signal/putmem_signal_nbi`
2. `get/get_nbi`
3. `quiet`

语义约定:

1. `put*` 表示本地源到目标 `pe`。
2. `get*` 表示从远端 `pe` 读到本地目标。
3. `quiet` 表示对已发起异步通信的完成等待语义。

### 3.2 同步原语

1. `barrier_core/barrier_all/sync_all`
2. `pipe_barrier(pipe=...)`
3. `cross_core_set_flag/cross_core_wait_flag`

语义约定:

1. 核内/核间同步应显式记录。
2. 资源间顺序必须可回溯到同步事件。

### 3.3 信号与等待原语

1. `signal_set/signal_add/signal_fetch`
2. `signal_wait_until`
3. `wait_until/test`（单地址基础族）

语义约定:

1. `signal_wait_until` 前端可记录 `assume_*`。
2. `assume_*` 仅是前端折衷信息, 不是后端放行依据。

### 3.4 地址与 team 原语

1. `peer_ptr`
2. `team_*`

语义约定:

1. 前端入参采用 SHMEM 风格语义。
2. 地址解析/映射属于实现细节, 但结果必须可追溯。

### 3.5 计算阶段原语

1. `compute_stage(..., resource_claims=...)`

语义约定:

1. 仅记录资源占用和数据搬移事实。
2. 不承担跨资源依赖编排语义。
3. `deps/schedule_by_deps/depends_on/allow_overlap` 已移除, 新建模禁止使用。

### 3.6 集合通信建模策略（当前口径）

1. 稳定公共接口:
   - 以 `netidsl/__init__.py` 为准。
2. 集合通信表达方式:
   - 通过基础原语组合建模, 即 `RMA + signal + barrier/sync`。
   - 典型参考: ` examples/collective/allgather/allgather.py `, ` examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py `。
3. 高阶 collective API 状态:
   - 当前不作为稳定公共契约对外导出。
   - 如需引入, 必须先有 SHMEM 证据, 再补齐 L2->L3 和测试矩阵。
4. 历史命名:
   - 历史草稿接口不作为现状依据。

### 3.7 原语调用的运行时约束（RankRuntime）

1. 每个 rank 必须使用独立 runtime 对象:
   - `runtime = create_runtime(rank=..., nranks=...)`
2. 原语必须运行在该 runtime 的 kernel 执行上下文内:
   - 通过 `runtime.launch_kernel(...)` 进入。
3. 推荐使用链路:
   - `create_runtime -> malloc -> launch_kernel -> generate -> finalize`
4. 原语语义以“每个 rank 独立 runtime 执行上下文”为前提。

## 4. L2 -> L3 映射基线

以下是当前推荐的语义映射口径（用于 trace 可追溯）:

1. RMA（MTE 典型链路）
   - `OP_COPY_GM2UB`（MTE2）
   - `OP_SET_FLAG/OP_WAIT_FLAG`（例如 `MTE2_MTE3`）
   - `OP_COPY_UB2GM`（MTE3）
2. 信号等待（Cross-rank 软件链路）
   - `gm_store -> cache_line_invalidate -> signal_wait/test`
3. 核间同步
   - `SyncAll` / `CrossCore*` 事件显式入 trace

说明:

1. 若某原语尚无完整 L3 下钻, 使用占位 `OP_<PRIMITIVE>_PH`。
2. 占位必须带 `gap_reason` 并在文档标记“待下钻”。

## 5. 前后端边界（强制）

1. 前端 DSL:
   - 负责记录语义事实:
     - 原语参数语义
     - 资源事实
     - 同步事件事实
2. 后端 simulator:
   - 负责求解执行行为:
     - 依赖配对
     - 阻塞/释放
     - 资源排队
     - 时延计算
3. 后端实现策略不得反向定义前端 API 语义。

## 6. 反模式清单（禁止新增）

1. 通过“代码顺序”自动推断跨资源依赖。
2. 新增阶段 token 风格的依赖抽象替代同步原语。
3. 在原语文档中写入无证据的性能数字并作为事实承诺。
4. 将后端调度规则直接写成前端原语语义。

## 7. SHMEM 证据锚点

1. MTE2/MTE3 握手:
   - ` references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:62 `
   - ` references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:67 `
2. allgather 事件流水:
   - ` references/shmem/examples/allgather/allgather_kernel.cpp:82 `
   - ` references/shmem/examples/allgather/allgather_kernel.cpp:91 `
   - ` references/shmem/examples/allgather/allgather_kernel.cpp:142 `
3. dispatch+combine 核间同步:
   - ` references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:615 `
   - ` references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:661 `
   - ` references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:716 `
4. 跨 rank 软件同步:
   - ` references/shmem/examples/dispatch_gmm_combine/include/sync_util.h:58 `
   - ` references/shmem/examples/dispatch_gmm_combine/include/sync_util.h:68 `
   - ` references/shmem/examples/dispatch_gmm_combine/include/sync_util.h:71 `

## 8. 相关文档

1. ` docs/knowledge/ASCEND_EXECUTION_PARADIGM.md `
2. ` docs/knowledge/SYNC_EVENT_MODEL.md `
3. ` docs/knowledge/MTE_ENGINE_MODELING.md `
4. ` docs/knowledge/dispatch_combine_shmem_alignment.md `
5. ` docs/NETIDSL_FULL_GUIDE.md `
