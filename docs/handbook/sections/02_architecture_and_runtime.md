# 02. 架构与运行时

## 2.1 分层模型 (L0-L3)

NetiDSL 运行时采用 4 层模型, 用于同时满足用户视角可读性和硬件行为可追溯性:

- L0 HostLifecycle: `create_runtime/malloc/launch/generate/finalize` 等宿主侧生命周期事件, 负责用户体验流, 不作为默认性能分析事实源.
- L1 Kernel: kernel 的开始与结束边界, 用于定义统计窗口与汇总视图.
- L2 Primitive: `put/get/signal/barrier/quiet` 等 DSL 原语语义层.
- L3 HardwareOp: copy/post/poll/flag/cache 等可执行硬件动作层, 是最低层事实源.

运行时记录上, L1-L3 通过 `Operation.level` 显式区分为 `kernel | primitive | hardware`, 并统一落入同一操作序列, 便于跨层关联和视图切换. 参考实现: `netidsl/core/operation.py`, `netidsl/device/kernel.py`.

默认性能分析窗口为 `OP_KERNEL_START -> OP_KERNEL_END` (L1 边界), 并允许按 `kernel/primitive/hardware` 粒度输出.

## 2.2 模块边界: host/device/hardware/codegen

- Host 边界: 负责 rank 级运行时对象管理、内存分配与 kernel 结果聚合. `RankRuntime` 持有当前 rank 的 `HostContext`, 后者持有 `buffers/kernels/hw_config/topology` 和地址转换器. 参考: `netidsl/host/runtime.py`, `netidsl/host/context.py`.
- Device 边界: 负责 kernel 执行调度、AIV 并行仿真、原语分解补全、操作记录. `KernelExecutor` 与 `KernelContext` 位于这一层. 参考: `netidsl/device/kernel.py`.
- Hardware 边界: 负责地址/内存等硬件语义基础能力. 地址映射由 `AddressTranslator.translate` 定义并校验. 参考: `netidsl/hardware/address.py`.
- Core 数据边界: `Operation` 统一承载跨层事件结构, `Buffer` 统一承载内存对象抽象. 参考: `netidsl/core/operation.py`, `netidsl/core/buffer.py`.
- Codegen 边界: 消费记录后的 `Operation` 序列并序列化/导出 trace (pb/csv/json/html). 该边界不改变执行语义, 仅做表示转换.

设计原则是: 行为事实在 L3 只记录一次, 再通过 `kernel_id/op_id/parent_op_id` 回链到 L2/L1, 从而保持去重和可追溯.

## 2.3 运行时执行流: create_runtime -> malloc -> launch_kernel -> generate -> finalize

端到端执行流程如下:

1. `create_runtime(rank, nranks, heap_base, p2p_heap_bases, runtime_config)` 创建 `RankRuntime`, 并在内部创建该 rank 的 `HostContext`.
2. `runtime.malloc(size)` 在当前 runtime 的对称堆上线性分配 `Buffer`, 返回带地址的内存对象.
3. `runtime.launch_kernel(kernel_func, args, aiv_num)` 创建 `KernelExecutor` 并调用 `execute()`.
4. `KernelExecutor` 仅在当前 runtime 的 rank 上循环 AIV, 每次创建 `KernelContext`, 记录 `OP_KERNEL_START`.
5. kernel 函数运行期间, device 原语会通过 `KernelContext.record_operation()` 写入 `Operation`.
6. kernel 结束时执行 L3 覆盖检查 (`ensure_l3_coverage`), 必要时注入 placeholder 硬件操作, 随后记录 `OP_KERNEL_END`.
7. `runtime.launch_kernel` 返回本次操作序列并追加到 `runtime.host_ctx.kernels`, 供后续 codegen 使用.
8. `runtime.generate(output_path)` 合并当前 runtime 的 kernel 操作并导出 `pb/csv/json/html`.
9. `runtime.finalize()` 清理当前 runtime 的激活上下文.

关键实现参考: `netidsl/host/runtime.py`, `netidsl/host/context.py`, `netidsl/device/kernel.py`, `netidsl/core/operation.py`.

建模约束:

1. 每个 rank 使用独立 runtime 对象。
2. 每个 rank 在各自 runtime 中独立执行和收尾。
3. 多 rank 场景通过创建多个 runtime 分别执行, 再分别导出或汇总产物。

## 2.4 kernel_id / op_id 规则

- `kernel_id` 由执行器分配, 格式: `r{rank}_k{kernel_seq}_v{aiv_idx}`.
- `op_id` 由 `KernelContext` 顺序分配, 格式: `r{rank}_k{kernel_seq}_v{aiv_idx}_op{seq}`.
- `parent_op_id` 用于建立 L3 对 L2 的归属关系: primitive 记录后成为当前父节点, 后续 hardware 若未显式指定则自动挂载到该父节点.

这使得每条操作都能稳定定位到 rank/AIV/kernel 与父原语, 满足跨层关联需求. 参考: `netidsl/device/kernel.py`, `netidsl/core/operation.py`.

## 2.5 地址模型: 对称地址模板 + 全局地址

当前实现采用两类地址语义并行存在:

- 对称地址模板: 前缀 `0x0...`, 低 40 位表示 offset.
- 全局地址: 前缀 `0x(0x10 + rank)...`, 表示 owner PE 的全局对称地址空间.

默认情况下, `HostContext` 会为每个 PE 分配:

- `p2p_heap_bases[pe] = (0x10 + pe) << 40`
- 本 rank `heap_base` 默认取 `p2p_heap_bases[rank]`

地址转换规则由 `AddressTranslator.translate()` 实现:

1. 输入是本地对称区地址时, 取 offset 后映射到目标 PE.
2. 输入是模板地址 (`0 <= addr < 2^40`) 时, 直接拼到目标 PE base.
3. 输入是某个 owner 的全局地址时, 识别 owner 区间后按同 offset 映射到目标 PE.
4. 非对称/固定地址保持原样.

这保证了用户在 DSL 层可以主要围绕 "同 offset 对称对象" 进行建模, 不需要在业务代码中反复手工改写绝对地址.

实践约定:

- `put/get/signal_set/signal_add/signal_fetch` 推荐传 "模板地址 + pe".
- `signal_wait_until` 可直接传 "实际轮询地址", 远端轮询时通常先 `peer_ptr()`.
- `gm_store/gm_load` 支持 `pe` 显式 owner, 并记录 `sig_owner_pe/sig_offset` 元信息, 供同步匹配.

参考实现: `netidsl/host/context.py`, `netidsl/hardware/address.py`, `netidsl/core/buffer.py`, `netidsl/device/primitives/address.py`.

## 2.6 用户如何描述数据搬移

### 2.6.1 RMA 入口（L2）

用户主入口仍是 SHMEM 风格原语:

- 写路径: `put/put_nbi/putmem_signal_nbi`
- 读路径: `get/get_nbi`
- 完成语义: `quiet`
- 地址辅助: `peer_ptr`

语义规则:

- `put_nbi(dst, src, size, pe, engine)` 表示 "本地 src -> 远端 pe 的 dst".
- `get_nbi(dst, src, size, pe, engine)` 表示 "远端 pe 的 src -> 本地 dst".
- `dst/src` 优先按对称地址模板解释, 通过 `pe` 决定 owner.
- `engine` 需显式指定为 `MTE/SDMA/RDMA`; 不再从 topology 自动推断。

### 2.6.2 L2 -> L3 分解（通信事实）

以 MTE 引擎为例, `put/get` 的硬件行为被分解为:

1. `OP_COPY_GM2UB`（MTE2）
2. `OP_SET_FLAG(event_type=MTE2_MTE3)` + `OP_WAIT_FLAG(...)`
3. `OP_COPY_UB2GM`（MTE3）
4. 分块循环时插入 `MTE3_MTE2` 事件保证前后块串行

因此, 通信路径在 L3 上是可追溯的 copy + event 序列, 而不是单一黑盒 op.

对于 SDMA/RDMA, 也会记录显式硬件动作（post/poll/quiet）而非仅 L2 标签.

### 2.6.3 计算阶段中的搬移声明

`compute_stage(...)` 用于把 "阶段内资源占用和搬移事实" 显式化:

- `resource_claims` 必填键: `resource/engine/direction/bytes/scope/phase`
- 当前已支持的搬移 claim 下钻:
  - `MTE2: GM->UB/GM->L1`
  - `MTE1: L1->L0/L0->L1`
  - `MTE3: UB->GM`
  - `PIPE_FIX: L0->GM`
- `AIC/AIV` claim 下钻为计算占位事件 `OP_COMPUTE_STAGE_PH`

注意:

- `compute_stage` 的主职责是“记录事实”, 不是“定义跨资源调度规则”。
- `deps/schedule_by_deps/depends_on/allow_overlap` 已移除, 不可用于新建模。

这使 dispatch/combine 一类用例可以同时表达:

- 通信流量（logical/actual/scale bytes）
- 搬移路径（MTE1/2/3）
- 计算占位（AIC/AIV）

参考实现: `netidsl/device/primitives/rma.py`, `netidsl/device/engines/mte.py`, `netidsl/device/primitives/compute_trace.py`.

## 2.7 用户如何描述同步

同步相关原语覆盖 5 类语义:

1. HardEvent: `OP_SET_FLAG/OP_WAIT_FLAG`（`event_type + event_id`）
2. Pipe 屏障: `pipe_barrier(pipe=...)`
3. 跨核同步: `cross_core_set_flag(channel, value, pipe)` + `cross_core_wait_flag(channel, value)`
4. 核间同步: `sync_all()` / `barrier_core()` / `barrier_all()`
5. 跨 rank 软件同步: `cross_rank_sync(...)`（`gm_store + cache_line_invalidate + signal_wait_until`）

前后端边界（重要）:

1. DSL 前端只描述语义事实:
   - 原语语义、资源占用、同步事件输入。
2. simulator 后端才做执行求解:
   - 基于同步键和资源互斥计算依赖、阻塞与时延。
3. 后端实现细节不应改写前端语义契约。

信号等待语义:

- `signal_wait_until(sig_addr, cmp, cmp_val, ...)` 记录 `wait` 条件.
- 前端允许 `assume_satisfied/assume_value/assume_spins` 作为 DSL 折衷.
- 在 `wait_assume_strict=True` 下, 未提供 assume 会直接报错.
- 同步匹配优先用 `sig_owner_pe + sig_offset`, 必要时退化到 `sig_owner_pe + sig_addr`.

关键点:

- L3 里 "资源间依赖" 不应隐式写死, 必须经同步事件表达.
- `sync_all/pipe_barrier/wait_flag/signal_wait_check` 在后端会被当作 control gate, 阻塞同 AIV 后续事件.

参考实现: `netidsl/device/primitives/sync.py`, `netidsl/device/primitives/signal.py`, `netidsl/simulator/op_mapper.py`.

## 2.8 用户如何描述流水并行与多核协作

事实依据:

1. `references/CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf`
   - 2.2.2 抽象硬件架构（异步并行执行 + 同步信号流）
   - 2.2.4 编程范式（流水线任务组织）
   - 4.4.5.1/4.4.5.2（SetFlag/WaitFlag, PipeBarrier, SyncAll, CrossCore）
2. `references/shmem/src/device` 与 `references/shmem/examples`

Ascend 原生口径下, 推荐表达方式如下:

1. 默认并发:
   - 不同资源（MTE1/2/3, AIV, AIC, Scalar）默认可并发发射。
2. 显式同步:
   - 只通过 `SetFlag/WaitFlag`, `PipeBarrier`, `CrossCore*`, `SyncAll`, `signal_wait/test` 建立依赖。
3. 资源事实:
   - `compute_stage` 只记录占用和搬移事实, 不隐式插入跨资源依赖。

约束说明:

1. `deps/schedule_by_deps/depends_on/allow_overlap` 已移除。
2. 流水并行必须用显式同步原语描述, 不允许阶段 token 或 claim 级隐式依赖。

## 2.9 同步事件键与后端依赖求解

仿真管线为: `PB -> map_operation -> infer_dependencies -> schedule_events`.

依赖构建核心键:

- HardEvent key: `(rank, core, event_type, event_id)`
- CrossCore key: `(rank, channel, value)`
- Signal key: `(sig_owner_pe, sig_offset, "offset")` 或 `(sig_owner_pe, sig_addr, "addr")`
- Barrier/SyncAll key: `(rank, scope_key, occurrence)`（同类事件按出现次数分组）

求解规则:

1. 同 lane 互斥由 scheduler 自动保证.
2. 跨资源顺序应来自同步键配对。
3. `deps` 仅保留为事件级显式依赖输入, 不提供阶段 token 语义。
4. `OP_WAIT_FLAG/OP_SIGNAL_WAIT_CHECK/OP_ASCENDC_SYNCALL/OP_PIPE_BARRIER/OP_BARRIER_WAIT` 会形成同 AIV control gate.
5. 若同步 token 缺失, 不做无依据补边, 以 trace 语义缺失处理.

依赖语义基线见: `docs/knowledge/SYNC_EVENT_MODEL.md`.

## 2.10 时延模型与输出视图

后端时延采用统一公式:

- `delay_ns = static_delay_ns + size_bytes * 8 / bandwidth_gbps`

其中:

- `static_delay_ns` 来自 `LATENCY_NS` 与 `OP_LATENCY_NS`.
- `bandwidth` 按 local/remote 两套参数选择, 单位为 `Gbps`.
- copy 类 op 的 local/remote 由 GM 地址 owner 与当前 rank 比较得出.

输出层面:

- L1/L2/L3 可分别导出 CSV.
- simulator 生成的 swimlane JSON 以 L3 事件为事实源.
- HTML 工具按 `rank-aiv-engine` 展示 lane, 并可查看依赖链和事件详情.

参考实现: `netidsl/simulator/timing.py`, `netidsl/simulator/30-simulation-timing.toml`, `netidsl/simulator/pipeline.py`, `netidsl/codegen/trace_generator.py`.

## 2.11 建模建议清单（面向新功能）

新增通信/同步语义时, 推荐按以下顺序落地:

1. 先定义 L2 原语 API 与入参地址语义（模板地址还是实际地址）.
2. 明确 L2 对应的 L3 事件序列, 特别是同步事件键字段.
3. 禁止新增阶段 token 风格依赖字段, 依赖只能经显式同步原语表达.
4. 若暂不下钻到完整 L3, 使用统一占位命名 `OP_<PRIMITIVE>_PH` 并注明 gap reason.
5. 为关键同步链补单测:
   - 事件字段完整性
   - 依赖求解正确性
   - 多 AIV/多 rank 行为一致性
6. 最后用示例生成 `pb + swimlane json/html` 做可视化回归.
