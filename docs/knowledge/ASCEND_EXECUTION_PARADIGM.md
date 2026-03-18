# Ascend 编程模型与编程范式核对（SHMEM + 官方手册）

本文只回答两个问题:
1. Ascend 原生编程模型/范式的事实是什么.
2. NetiDSL 前端应该如何对齐这些事实.

结论: 采用“默认并发发射 + 显式同步约束”。

## 1. 事实来源与优先级

1. 第一优先级: ` references/CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf `
2. 第二优先级: ` references/shmem/src/device ` 与 ` references/shmem/examples `
3. 第三优先级: 本仓库知识文档

边界约束:
1. DSL 前端语义以 SHMEM 可观测行为为准.
2. 后端 simulator 机制属于实现层, 不反向定义前端 API 语义.

## 2. PDF 事实锚点（可反查）

### 2.1 编程模型

1. 2.2.2 抽象硬件架构（PDF 文档页 19-20）
   - AI Core 抽象为计算单元（Scalar/Vector/Cube）、存储单元（Local/Global）和 DMA 搬运单元.
   - Scalar 发射指令到不同执行单元队列, 各单元异步并行执行.
2. 同节明确三条流
   - 指令流
   - 同步信号流
   - 数据流

### 2.2 编程范式

1. 2.2.4.1.1.1 典型算子的编程范式（PDF 文档页 24, 59）
   - 以流水线方式组织任务.
   - 矢量典型三阶段: CopyIn / Compute / CopyOut.
   - 通过 TQue 进行阶段通信与同步, 通过 TPipe 管理资源.

### 2.3 同步原语语义

1. 4.4.5.1.2.2 SetFlag/WaitFlag（PDF 文档页 1153-1154）
   - SetFlag: 源侧读写完成后置位.
   - WaitFlag: 未满足时阻塞后续指令; 满足时清位并继续.
2. 4.4.5.1.3 SetFlag/WaitFlag(ISASI)（PDF 文档页 1154-1156）
   - HardEvent 名称是“源流水_目标流水”.
   - `SetFlag/WaitFlag` 必须成对, 参数必须一致.
3. 4.4.5.1.4 PipeBarrier(ISASI)（PDF 文档页 1156-1157）
   - 仅约束指定 pipe.
   - `PIPE_ALL` 为全 pipe 屏障.
   - `PipeBarrier<PIPE_S>()` 会触发硬件错误.
4. 4.4.5.2.3 SyncAll（PDF 文档页 1164-1166）
   - 用于核间数据依赖同步.
5. 4.4.5.2.4/2.5 CrossCoreSetFlag/WaitFlag（PDF 文档页 1167-1171）
   - 分离模式核间同步.
   - mode 0/1/2 分别对应全核、AIV 间、AIC-AIV 间控制.
   - Wait 在计数器未到达时阻塞后续.

## 3. 对 NetiDSL 前端的直接约束

1. 默认并发
   - MTE1/MTE2/MTE3/AIV/AIC 视为独立资源队列.
2. 显式同步
   - 顺序只由 `SetFlag/WaitFlag`, `PipeBarrier`, `CrossCore*`, `SyncAll`, `signal_wait/test` 表达.
3. 禁止隐式依赖
   - 不能用代码先后或“阶段 token”假设跨资源顺序.
4. `compute_stage` 定位
   - 只描述资源占用与搬运事实, 不作为依赖编排语义本体.

## 4. SHMEM 交叉验证

1. MTE2/MTE3 握手链:
   - ` references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:62 `
   - ` references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:67 `
2. allgather 事件流水:
   - ` references/shmem/examples/allgather/allgather_kernel.cpp:82 `
   - ` references/shmem/examples/allgather/allgather_kernel.cpp:91 `
3. dispatch+combine 核间/跨 rank:
   - ` references/shmem/examples/dispatch_gmm_combine/include/dispatch_gmm_combine.h:615 `
   - ` references/shmem/examples/dispatch_gmm_combine/include/sync_util.h:58 `

## 5. 相关文档入口

1. 同步机制基线: ` docs/knowledge/SYNC_EVENT_MODEL.md `
2. MTE 建模口径: ` docs/knowledge/MTE_ENGINE_MODELING.md `
3. 全景说明: ` docs/NETIDSL_FULL_GUIDE.md `
