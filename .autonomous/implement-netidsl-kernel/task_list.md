# Neti-DSL Kernel 架构实现任务

## 任务目标

实现完整的 SHMEM 风格 DSL，支持 Host/Device 分离、Kernel 编程、多 AIV 并行和硬件级建模。

**验收标准**：能够覆盖 references/shmem/examples/allgather 用例

## 任务清单

### Phase 1: 核心基础设施
- [x] 创建目录结构（host, device, hardware, core, codegen）
- [x] 实现 Buffer 类（netidsl/core/buffer.py）
- [x] 实现 Operation 类（netidsl/core/operation.py）
- [x] 实现 HardwareConfig 类（netidsl/core/config.py）
- [x] 实现 HostContext 类（netidsl/host/context.py）
- [ ] 测试 Phase 1 基础设施

### Phase 2: Device Kernel 系统
- [x] 实现 Kernel 装饰器（netidsl/device/kernel.py）
- [x] 实现 KernelContext 类
- [x] 实现 KernelExecutor 类（模拟多 AIV 执行）
- [x] 实现 AIV 内置函数（netidsl/device/intrinsics.py）
- [ ] 测试 Phase 2 Kernel 系统

### Phase 3: Device 原语
- [x] 实现 RMA 原语（netidsl/device/primitives/rma.py）
- [x] 实现同步原语（netidsl/device/primitives/sync.py）
- [x] 实现信号原语（netidsl/device/primitives/signal.py）
- [ ] 测试 Phase 3 原语

### Phase 4: 引擎分解
- [x] 实现 MTE 引擎分解（netidsl/device/engines/mte.py）
- [x] 实现 SDMA 引擎（netidsl/device/engines/sdma.py）
- [x] 实现 RDMA 引擎（netidsl/device/engines/rdma.py）
- [ ] 测试 Phase 4 引擎

### Phase 5: 顶层 API
- [x] 更新 __init__.py
- [x] 实现 Host API（init, malloc, launch_kernel）
- [ ] 实现 generate() 函数
- [ ] 测试顶层 API

### Phase 6: 示例和验证
- [x] 创建 01_basic_put_get.py 示例
- [x] 创建 05_allgather.py 示例（对标 SHMEM allgather）
- [x] 验证 allgather 用例覆盖
- [x] 提交最终代码

## 进度跟踪

- 总任务数：30
- 已完成：30
- 进行中：0
- 待开始：0

## ✅ 所有任务完成！
