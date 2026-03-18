# References 对 NetiDSL 建模真实性改进报告（L2/L3，Driver 重点）

更新时间: 2026-02-26

## 1. 结论先行

1. ` references/pto-isa ` 更适合作为 **L2 语义契约 + L2->L3 约束** 的参考, 不适合作为 driver 级 L3 真值源。
2. ` references/driver ` 中存在大量 **L3 具体实现证据**（`ioctl`、`attach/detach`、`grp`、`thread`、`queue`、`sq/cq`、`wait_event/timeout`）, 是 NetiDSL 提升真实性的关键来源。
3. NetiDSL 当前在 MTE 路径已经有较好分解, 但 RDMA/SDMA 和 driver 生命周期建模明显偏粗, 结果是“语义可跑通, 资源行为不真实”。
4. 建议将 L3 从“通信操作”扩展为“通信操作 + driver 资源生命周期 + 错误/超时路径”, 并将这些事实挂到 `kernel_id/op_id` 上可追溯。

## 2. 参考目录 L2/L3 借鉴矩阵

| 目录 | 更适合层级 | 可借鉴内容 | 关键证据 |
| --- | --- | --- | --- |
| ` references/shmem ` | L2 + L3 | 原语语义、引擎分解、sync/signal 真实链路 | ` references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:62 `, ` references/shmem/include/device/gm2gm/engine/shmem_device_rdma.h:30 `, ` references/shmem/include/device/gm2gm/engine/shmem_device_sdma.h:29 `, ` references/shmem/examples/dispatch_gmm_combine/include/sync_util.h:58 ` |
| ` references/pto-isa ` | L2 主, L3 次 | 虚拟 ISA->IR->后端契约、显式 event/sync、合法性检查 | ` references/pto-isa/docs/mkdocs/src/manual/09-virtual-isa-and-ir.md:10 `, ` references/pto-isa/docs/isa/TSYNC.md:43 `, ` references/pto-isa/include/pto/npu/a2a3/TSync.hpp:121 `, ` references/pto-isa/include/pto/npu/a2a3/TLoad.hpp:450 ` |
| ` references/driver ` | L3 主 | `ioctl` 路径、设备/组/线程/队列/sqcq 生命周期、wait/timeout/error | ` references/driver/src/ascend_hal/svm/v2/devmm/devmm_svm.c:823 `, ` references/driver/src/ascend_hal/esched/comm/event_sched.c:614 `, ` references/driver/src/ascend_hal/esched/comm/event_sched.c:636 `, ` references/driver/src/ascend_hal/queue/dc/core/queue.c:248 `, ` references/driver/src/ascend_hal/trs/core/trs_interface.c:199 ` |
| ` references/runtime ` | L1/L2 桥接, 含部分 L3 接口 | runtime 生命周期到 HAL 的桥接（stream->sq/cq、callback、report） | ` references/runtime/src/runtime/c/feature/src/api.c:62 `, ` references/runtime/src/runtime/c/feature/src/stream.c:33 `, ` references/runtime/src/runtime/c/feature/src/rt_ctrl_model.c:85 ` |
| ` references/hcomm ` | L2 主, L3 桥接 | 通信 API 到 HAL adapter/dlsym 的桥接 | ` references/hcomm/src/framework/communicator/impl/independent_op/data_api/hccl_api_data_cpu.cc:197 `, ` references/hcomm/src/platform/common/adapter/adapter_hal.cc:86 `, ` references/hcomm/src/platform/common/dlhal_function.cc:133 ` |
| ` references/pypto ` | L2 主, 少量 L3 | 设备执行管理 + 部分 `ioctl/halMemCtl` 调用路径 | ` references/pypto/framework/src/machine/device/aicore_manager.cpp:27 `, ` references/pypto/framework/src/machine/runtime/runtime.cpp:30 ` |
| ` references/Triton-distributed ` | L2 主 | notify/wait、对称内存、collective 组合模式 | ` references/Triton-distributed/docs/primitives.md:14 `, ` references/Triton-distributed/docs/getting-started/tutorials/01-distributed-notify-wait.rst:75 `, ` references/Triton-distributed/docs/getting-started/tutorials/02-intra-node-allgather.rst:24 ` |

## 3. PTO 到底更适合 L2 还是 L3

### 3.1 结论

PTO 更适合 NetiDSL 的 **L2（主）**，以及 **L2->L3 的规则约束（次）**，不适合直接当作 driver 级 L3 真值。

### 3.2 为什么说“主 L2”

1. PTO 文档本身定义的是三层契约: Virtual ISA、IR、Backend Lowering, 明确“后端特化必须保持可观测语义”。
   - 证据: ` references/pto-isa/docs/mkdocs/src/manual/09-virtual-isa-and-ir.md:10 `
2. `TSYNC` 文档强调显式事件和 barrier 语义, 是语义契约层表达。
   - 证据: ` references/pto-isa/docs/isa/TSYNC.md:43 `
3. `TLOAD` 文档和实现包含 dtype/layout/shape 等合法性约束, 更像“可执行规范”。
   - 证据: ` references/pto-isa/docs/isa/TLOAD.md:49 `, ` references/pto-isa/include/pto/npu/a2a3/TLoad.hpp:450 `

### 3.3 PTO 对 L3 的可借鉴边界

1. 可借鉴“流水线和事件规则”: 单 op `TSYNC` 仅支持 `PIPE_V` 等约束可直接转化为 NetiDSL 校验器规则。
   - 证据: ` references/pto-isa/include/pto/npu/a2a3/TSync.hpp:125 `
2. 可借鉴“事件 token 机制”: `WaitAllEvents` 和事件计数器可映射为 NetiDSL 的显式依赖键。
   - 证据: ` references/pto-isa/include/pto/common/event.hpp:110 `, ` references/pto-isa/include/pto/common/event.hpp:136 `
3. 不可直接借鉴 driver 行为: PTO 不提供 `attach/group/sqcq/ioctl/wait_event` 这些 host-driver 资源链路。

## 4. NetiDSL 当前偏差（按严重度）

### P0: 必须优先修正

1. **缺 driver 生命周期建模（attach/group/thread/queue/sq-cq）**。  
   NetiDSL 目前 host 侧主要是地址和 buffer 管理, 没有 driver 资源状态机。
   - 现状证据: ` netidsl/host/context.py:11 `, ` netidsl/host/runtime.py:10 `
   - 参考证据: ` references/driver/src/ascend_hal/esched/comm/event_sched.c:614 `, ` references/driver/src/ascend_hal/esched/comm/event_sched.c:1121 `, ` references/driver/src/ascend_hal/trs/core/trs_interface.c:199 `

2. **RDMA/SDMA L3 过粗, 难以反映真实资源行为**。  
   NetiDSL 的 SDMA 当前只有单个 `OP_SDMA_POST_SEND`, RDMA 主要是 `post_send/poll_cq` 两步抽象。
   - 现状证据: ` netidsl/device/engines/sdma.py:7 `, ` netidsl/device/engines/rdma.py:6 `, ` netidsl/hardware/rdma_ops.py:11 `
   - 参考证据: ` references/driver/src/ascend_hal/queue/dc/core/queue.c:248 `, ` references/driver/src/ascend_hal/trs/core/trs_sqcq.c:995 `, ` references/runtime/src/runtime/c/feature/src/stream.c:33 `

3. **错误/超时路径几乎未建模**。  
   driver 明确存在 wait 中断、timeout、参数校验失败等路径, 但 NetiDSL 目前基本默认成功。
   - 参考证据: ` references/driver/src/ascend_hal/esched/comm/event_sched.c:654 `, ` references/driver/src/ascend_hal/esched/comm/event_sched.c:659 `, ` references/driver/src/ascend_hal/svm/v2/devmm/devmm_svm.c:835 `

### P1: 重要但可次阶段修正

1. **L3 操作语义字段不足以承载资源事实**。  
   `Operation` 目前以通用 `params` 为主, 未形成 driver 资源字段契约（如 `dev_id/grp_id/thread_id/sq_id/cq_id/ret_code/timeout`）。
   - 现状证据: ` netidsl/core/operation.py:4 `

2. **quiet 对 RDMA 完成性的表达偏粗**。  
   当前通过扫描 `OP_RDMA_POST_SEND` 后统一 `poll_cq`，缺少 queue/sq/cq 粒度和超时语义。
   - 现状证据: ` netidsl/device/primitives/rma.py:279 `
   - 参考证据: ` references/driver/src/ascend_hal/esched/comm/event_sched.c:636 `, ` references/driver/src/ascend_hal/trs/core/trs_interface.c:199 `

3. **测试更偏“有无某个 op”，缺“顺序/状态机/失败路径”断言**。  
   - 现状证据: ` tests/unit/test_sdma_rdma.py:31 `, ` tests/unit/test_decomposition.py:30 `

## 5. Driver 重点改造建议（可执行）

### 5.1 新增 L3 操作簇（建议）

1. 设备与调度生命周期:
   - `OP_DRV_ATTACH_DEVICE`, `OP_DRV_DETACH_DEVICE`
   - `OP_DRV_CREATE_GRP`, `OP_DRV_DESTROY_GRP`
   - `OP_DRV_SUBSCRIBE_EVENT`, `OP_DRV_WAIT_EVENT`, `OP_DRV_ACK_EVENT`
2. 队列/流资源:
   - `OP_DRV_SQCQ_ALLOC`, `OP_DRV_SQCQ_FREE`
   - `OP_DRV_QUEUE_CREATE`, `OP_DRV_QUEUE_ATTACH`, `OP_DRV_QUEUE_GRANT`
3. 内存与 ioctl:
   - `OP_DRV_IOCTL_MEMCPY`, `OP_DRV_IOCTL_MAP`, `OP_DRV_IOCTL_ADVISE`
4. 异常路径:
   - `OP_DRV_TIMEOUT`, `OP_DRV_ERROR`

> 上述命名用于 NetiDSL trace 统一口径, 并不要求与 driver API 名一一同名。

### 5.2 L2->L3 分解调整（示例）

以 `put_nbi(engine='RDMA')` 为例, 建议从:

- 当前: `OP_PUT_NBI -> OP_RDMA_POST_SEND`

调整为:

- 目标: `OP_PUT_NBI -> OP_DRV_ATTACH_DEVICE(once) -> OP_DRV_SQCQ_ALLOC(once per stream) -> OP_RDMA_BUILD_WQE -> OP_RDMA_POST_SEND -> OP_RDMA_RING_DOORBELL -> OP_RDMA_POLL_CQ/OP_DRV_WAIT_EVENT`

以 `quiet()` 为例, 建议从:

- 当前: `OP_PIPE_BARRIER + OP_RDMA_POLL_CQ + OP_CACHE_FLUSH`

调整为:

- 目标: `OP_PIPE_BARRIER + OP_DRV_WAIT_EVENT(timeout=...) + OP_RDMA_POLL_CQ + OP_DRV_ACK_EVENT + OP_CACHE_FLUSH`

### 5.3 状态模型调整

1. 在 ` netidsl/hardware/ ` 新增 driver 状态对象, 最少包含:
   - `dev_id/grp_id/thread_id/sq_id/cq_id`
   - `attached`, `subscribed`, `pending_events`, `last_error`
2. 在 ` netidsl/device/kernel.py ` 保持 kernel 关联键不变, 但给新增 driver-op 全部打上 `parent_op_id`。
3. 在 ` netidsl/simulator/op_mapper.py ` 增加新 op 的 engine/阻塞属性映射。

## 6. 分阶段落地路线

### 阶段 A（先补真实性骨架）

1. 增加 driver 生命周期 op 与状态对象。
2. 把 RDMA/SDMA 从“单 op”扩为“prepare/submit/wait”三段。
3. 在 ` tests/unit/test_decomposition.py ` 增加顺序断言（必须含 attach/sqcq/wait）。

### 阶段 B（补约束与失败路径）

1. 引入约束校验:
   - SDMA 通道上限（参考 ` ACLSHMEM_SDMA_MAX_CHAN `）  
     证据: ` references/shmem/include/device/gm2gm/engine/shmem_device_sdma.h:31 `
   - RDMA 同一 PE 并发限制提示  
     证据: ` references/shmem/include/device/gm2gm/engine/shmem_device_rdma.h:32 `
2. 增加 timeout/error 注入和 trace 表达。
3. 在 ` tests/unit/test_trace_serialization.py ` 增加 `ret_code/timeout/resource_id` roundtrip 测试。

### 阶段 C（补 IR/Verifier 风格规则）

1. 借鉴 PTO 的合法性检查机制, 增加 L2 参数校验器（dtype/layout/shape/pipe 规则）。
2. 把 `gap_reason` 从“占位说明”扩展为“规则违反说明 + 证据键”。

## 7. 哪些参考不要直接照搬

1. ` references/runtime/src/runtime/cmodel_driver/driver_api.c ` 主要是 cmodel/stub 语义, 不应当作真实硬件行为标定。
2. ` references/hcomm/src/platform/common/adapter/adapter_hal.cc ` 内有大量返回成功的占位接口, 适合学“接口分层”, 不适合学“真实 L3 行为”。
3. Triton-distributed 是 NVIDIA/NVSHMEM 生态, 可借鉴 L2 编程模式, 不直接映射 Ascend driver 细节。

## 8. 对 NetiDSL 当前建模“不对点”的简明判定

1. 不在于 L2 原语名字错, 而在于 **L3 事实源不足**。
2. 不在于没有 trace, 而在于 **trace 缺资源生命周期与失败路径**。
3. 不在于 MTE 路径, 主要在 **RDMA/SDMA + driver** 缺“真实执行链条”。

---

若按本报告执行, NetiDSL 能从“语义可演示”提升到“行为可解释、性能可定位、问题可归因”的建模层级。
