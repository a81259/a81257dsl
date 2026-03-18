# Neti-DSL 开发指南

## 项目概述

Neti-DSL（缩写 `nl`）是一个完整的 SHMEM 风格 DSL，支持 Host/Device 分离、Kernel 编程、多 AIV 并行和硬件级建模。

## NPU 硬件建模

### 内存层次

**GM (Global Memory)**
- 大小：32GB
- 访问：所有 PE 可访问
- 类型：对称内存模型

**UB (Unified Buffer)**
- 大小：256KB-512KB（可配置）
- 所有权：每个 AICore 内共享（不是每个 AIV 独有）
- 访问：只能通过 MTE 引擎
- 用途：MTE 流水线中转

### 计算单元

```
NPU
  └─ AICore (多个)
      ├─ AIV (2个) - 向量计算单元
      ├─ AICube (1个) - 矩阵计算单元
      ├─ UB (1个) - 统一缓冲区（AICore 内共享）
      └─ MTE (1个) - 内存传输引擎
```

**关键约束**：
- UB 是 AICore 内共享的，需要显式建模
- 多 AIV 执行时需要模拟 16 次 Kernel 执行（每个 AIV 一次）
- 每个 AIV 通过 `get_aiv_idx()` 获取索引，执行不同代码段

### 数据传输引擎

**MTE (Memory Transfer Engine)**
- MTE2: GM → UB（GM 可以是 remote）
- MTE3: UB → GM（GM 可以是 remote）
- 协议：HCCS
- 分解：put_nbi 分解到 copy_gm2ub + set_flag + wait_flag + copy_ub2gm

**SDMA (System DMA)**
- 用途：GM2GM（GM 可以是 remote）
- 协议：HCCS
- 不分解（硬件直接操作）

**RDMA (Remote DMA)**
- 用途：GM2GM（GM 是 remote）
- 协议：RoCE
- 不分解（硬件直接操作）

**引擎选择**：
- 由配置文件中用户配置两个 PE 间存在的协议决定
- 可同时存在多种协议，因此需要用户显式指定引擎
- 不同引擎对应不同操作类型：
  - OP_MTE_PUT_NBI / OP_MTE_GET_NBI
  - OP_SDMA_PUT_NBI / OP_SDMA_GET_NBI
  - OP_RDMA_WRITE / OP_RDMA_READ

### 硬件事件

**SetFlag/WaitFlag**
- 事件 ID：0-7（每个 AIV 8 个）
- MTE2_MTE3：MTE2 完成通知，MTE3 可以开始
- MTE3_MTE2：MTE3 完成通知，MTE2 可以开始下一轮

**PipeBarrier**
- 作用范围：本地 AIV 内
- 用途：等待所有管道操作完成

**barrier_core()**
- 作用范围：所有 AIV 同步
- 算法：Dissemination（O(logN)）
- 需要显式记录为 OP_BARRIER_CORE

**同步层次**：
1. PipeBarrier：单个 AIV 内流水线同步
2. SetFlag/WaitFlag：AIV 间事件同步
3. barrier_core()：所有 AIV 同步
4. barrier()：跨 PE 全局同步

## 项目架构

### 目录结构

```
netidsl/
├── host/                    # Host 端 API
│   ├── context.py          # 全局上下文管理
│   ├── memory.py           # 内存分配（malloc）
│   ├── stream.py           # Stream 管理
│   └── topology.py         # 拓扑信息管理
│
├── device/                  # Device 端 API
│   ├── kernel.py           # Kernel 装饰器和执行
│   ├── intrinsics.py       # AIV 内置函数
│   │                       # - get_aiv_idx(), get_aiv_num()
│   │                       # - my_pe(), n_pes()
│   │
│   ├── primitives/         # Device 原语
│   │   ├── rma.py         # put, get, put_nbi, get_nbi
│   │   ├── sync.py        # barrier, fence, quiet
│   │   └── signal.py      # signal_op, signal_wait
│   │
│   └── engines/            # 引擎实现
│       ├── mte.py         # MTE 引擎（分解到 UB）
│       ├── sdma.py        # SDMA 引擎
│       └── rdma.py        # RDMA 引擎
│
├── hardware/               # 硬件级原语
│   ├── ub_ops.py          # copy_gm2ub, copy_ub2gm
│   ├── events.py          # set_flag, wait_flag
│   └── barrier.py         # pipe_barrier
│
├── core/                   # 核心数据结构
│   ├── operation.py       # Operation 类
│   ├── buffer.py          # Buffer 类
│   └── config.py          # 硬件配置
│
└── codegen/                # 代码生成
    ├── proto/             # Protobuf 定义
    └── generator.py       # 生成器
```

### 层次结构

```
Layer 4: Python API (nl.*)
  ├─ Host API: init(), malloc(), launch_kernel()
  └─ Device API: 在 @nl.kernel 内使用

Layer 3: Kernel (用户自定义)
  ├─ @nl.kernel 装饰器
  ├─ 多 AIV 并行执行
  └─ 调用 Device 原语

Layer 2: Device 原语
  ├─ RMA: put(), get(), put_nbi(), get_nbi()
  ├─ Sync: barrier(), fence(), quiet()
  └─ Signal: signal_op(), signal_wait()

Layer 1: 引擎层
  ├─ MTE: 分解到 UB 流水线
  ├─ SDMA: 硬件操作
  └─ RDMA: 硬件操作

Layer 0: 硬件原语
  ├─ copy_gm2ub(), copy_ub2gm()
  ├─ set_flag(), wait_flag()
  └─ pipe_barrier()
```

## 项目守则

### 实现原则
- **参考 SHMEM 代码**：所有实现必须参考 `references/shmem/src/device` 的代码
- **不要凭空臆想**：不确定的实现细节，先研究 SHMEM 源码
- **保持一致性**：实现方式应与 SHMEM 的设计思路一致
- **最小化设计**：只实现必要功能，避免冗余和别名兼容性
- **瞬间完成模型**：所有操作在瞬间完成，不模拟时间（仅记录操作序列）

### 文档管理原则
- **迭代优先**：尽量更新旧文档，不要创建新文档
- **主题分离**：只有主题完全不同时才创建新文档
- **集中管理**：所有文档放在 `docs/` 目录
- **及时清理**：过时文档移到 `archive/` 目录

### 代码风格

**硬件原语内部记录操作**：
- 硬件原语（copy_gm2ub、copy_ub2gm、set_flag、wait_flag）内部调用 `ctx.record_operation()`
- 上层代码直接调用硬件原语，无需手动记录
- 代码更简洁，符合硬件行为抽象

```python
# ✅ 好的写法（硬件原语内部记录）
MemoryOps.copy_gm2ub('UB', src_addr + offset, ub_size)
HardwareEvents.set_flag(sync_id, HardwareEvents.MTE2_MTE3)

# ❌ 不好的写法（手动记录）
ctx.record_operation(MemoryOps.copy_gm2ub('UB', src_addr + offset, ub_size))
ctx.record_operation(HardwareEvents.set_flag(sync_id, HardwareEvents.MTE2_MTE3))
```

**使用 Early Return**：
- 优先处理边界条件和特殊情况，提前返回
- 避免深层嵌套的 if-else
- 主逻辑保持在最外层，提高可读性

```python
# ✅ 好的写法（Early Return）
def put_nbi(dst, src, size, pe, engine=None, decompose=True):
    # 不分解：提前返回
    if engine != 'MTE' or not decompose:
        ctx.record_operation(Operation(...))
        return

    # MTE 分解：主逻辑在最外层
    remote_addr = translate(dst, pe)
    for i in range(repeat_times):
        copy_gm2ub(...)
        copy_ub2gm(...)
```

**无别名兼容性**：
- 不创建函数别名（如 `barrier()` 作为 `barrier_all()` 的别名）
- 每个函数有明确的语义和用途
- 保持 API 简洁有序

```python
# ✅ 好的写法（明确的函数）
def barrier_core():
    """AIV 内屏障同步"""
    pass

def barrier_all():
    """全局屏障"""
    pass

# ❌ 不好的写法（别名）
def barrier():
    """别名"""
    return barrier_all()
```

# ❌ 不好的写法（深层嵌套）
def put_nbi(dst, src, size, pe, engine=None, decompose=True):
    if engine == 'MTE' and decompose:
        # 主逻辑嵌套在 if 内
        remote_addr = translate(dst, pe)
        for i in range(repeat_times):
            copy_gm2ub(...)
            copy_ub2gm(...)
    else:
        ctx.record_operation(Operation(...))
```
> 写文档的时候总是加入一些实际代码作为佐证
### 多 AIV 执行

- Kernel 被执行 aiv_num 次（每个 AIV 一次）
- 每次执行时 `get_aiv_idx()` 返回不同值（0 到 aiv_num-1）
- 所有操作都标记 AIV 索引，用于后续分析

### 地址管理

- 用户提供本地地址或符号地址
- NetiDSL 负责地址转换（对称内存模型）
- 对称内存模型：所有 PE 在相同偏移量分配相同大小内存

### 引擎选择

- 用户可显式指定引擎或由拓扑配置自动选择
- 不同引擎对应不同操作类型
- MTE 引擎需要分解到 UB 流水线

### 同步机制

- barrier() 包含两部分：barrier_core（所有 AIV）+ 跨 PE 同步
- barrier_core() 需要显式记录为 OP_BARRIER_CORE
- pipe_barrier() 只在本地 AIV 内同步

## SHMEM 参考代码

### RMA 原语

- references/shmem/src/device/gm2gm/shmem_device_rma.hpp:264-295 (put/putmem)
- references/shmem/src/device/gm2gm/shmem_device_rma.hpp:79-110 (get/getmem)
- references/shmem/src/device/gm2gm/shmem_device_rma.hpp:608-648 (put_nbi 引擎选择)
- references/shmem/src/device/gm2gm/shmem_device_rma.hpp:464-504 (get_nbi 引擎选择)

### MTE 引擎

- references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:173-202 (mte_put_nbi)
- references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:48-77 (mte_get_nbi)
- references/shmem/src/device/ub2gm/mte/shmem_device_mte.hpp:64-102 (copy_gm2ub)
- references/shmem/src/device/ub2gm/mte/shmem_device_mte.hpp:17-54 (copy_ub2gm)

### SDMA 引擎

- references/shmem/src/device/gm2gm/engine/shmem_device_sdma.hpp:261-276 (sdma_put_nbi)
- references/shmem/src/device/gm2gm/engine/shmem_device_sdma.hpp:296-311 (sdma_get_nbi)

### RDMA 引擎

- references/shmem/src/device/gm2gm/engine/shmem_device_rdma.hpp:214-221 (rdma_write)
- references/shmem/src/device/gm2gm/engine/shmem_device_rdma.hpp:224-231 (rdma_read)

### 同步原语

- references/shmem/src/device/gm2gm/shmem_device_mo.hpp:16-37 (quiet/fence)
- references/shmem/src/device/gm2gm/shmemi_device_cc.h:47-73 (barrier_core)
- references/shmem/src/device/gm2gm/shmemi_device_cc.h:180-218 (barrier_all)

### 信号操作

- references/shmem/src/device/gm2gm/shmem_device_so.hpp:255-266 (signal_set)
- references/shmem/src/device/gm2gm/shmem_device_so.hpp:284-302 (signal_add)
- references/shmem/src/device/gm2gm/shmem_device_p2p_sync.hpp:19-64 (signal_wait)

### 多 AIV 示例

- references/shmem/examples/allgather/allgather_kernel.cpp:33-34 (GetBlockIdx/GetBlockNum)
- references/shmem/examples/allgather/allgather_kernel.cpp:56-66 (数据分片)
- references/shmem/examples/allgather/allgather_kernel.cpp:86-114 (多 AIV 条件执行)
- references/shmem/examples/kv_shuffle/kv_shuffle_kernel.cpp:86-114 (K/V Cache 交换)

### Host 端实现

- references/shmem/src/host/data_plane/shmemi_device_rma.cpp:120-173 (prepare_and_post_rma)
- references/shmem/src/host/data_plane/shmemi_device_rma.cpp:34-42 (ACLSHMEM_GLOBAL kernel)

### 地址转换

- references/shmem/src/device/gm2gm/shmem_device_mte.hpp:30-44 (aclshmem_ptr)

## 开发流程

### 环境配置

```bash
# 使用 uv 管理依赖
uv venv
source .venv/bin/activate
uv pip install protobuf pytest
```

### Git 工作流

```bash
# 当前在 main 分支
# 已创建备份分支：backup/phase3-primitives

# 开发流程
git checkout -b feature/kernel-architecture
# ... 实现代码 ...
git add -A
git commit -m "feat: implement kernel architecture"

# 测试通过后合并
git checkout main
git merge feature/kernel-architecture
```

### 测试策略

```bash
# 单元测试
pytest tests/unit/test_kernel.py
pytest tests/unit/test_primitives.py

# 集成测试
pytest tests/integration/test_allgather.py

# 示例测试
python examples/01_basic_put_get.py
python examples/05_allgather.py
```

### 测试输出验证

**使用 TraceGenerator 导出 CSV 进行验证**：

```python
#!/usr/bin/env python3
import netidsl as nl
from netidsl.codegen.trace_generator import TraceGenerator

# 初始化并执行 kernel
nl.init(rank=0, nranks=8)
# ... 设置拓扑、分配内存、执行 kernel ...
ops = kernel_func(...)

# 导出 CSV
generator = TraceGenerator(ops, nl._host_context)
generator.generate_csv('operations.csv')
```

**CSV 输出格式**：
- 列：`序号,Rank,AIV,操作类型,目标PE,大小,源地址,目标地址,参数`
- 目标PE：验证远端操作是否正确指定目标 PE
- 地址：验证内存地址是否正确（GM 地址为 0x 开头，UB 为 'UB'）
- 大小：验证数据传输大小是否符合预期

**验证要点**：
1. 目标 PE 字段不应为空（除了本地操作）
2. 地址应该是有效的 GM 地址或 'UB'
3. 操作序列应该符合算法逻辑（如 AllGather 的写/读阶段）

**示例**：
```bash
# 查看内存拷贝操作的目标 PE
grep "OP_COPY_GM2UB\|OP_COPY_UB2GM" operations.csv | head -30
```

## 实现检查清单

### Phase 1: 核心基础设施
- [ ] 创建目录结构
- [ ] 实现 Buffer 类
- [ ] 实现 Operation 类
- [ ] 实现 HardwareConfig 类
- [ ] 实现 HostContext 类

### Phase 2: Device Kernel 系统
- [ ] 实现 Kernel 装饰器
- [ ] 实现 KernelContext 类
- [ ] 实现 KernelExecutor 类（模拟多 AIV 执行）
- [ ] 实现 AIV 内置函数

### Phase 3: Device 原语
- [ ] 实现 RMA 原语（put, get, put_nbi, get_nbi）
- [ ] 实现同步原语（barrier, fence, quiet, pipe_barrier）
- [ ] 实现信号原语（signal_op, signal_wait）

### Phase 4: 引擎分解
- [ ] 实现 MTE 引擎分解
- [ ] 实现 SDMA 引擎（不分解）
- [ ] 实现 RDMA 引擎（不分解）

### Phase 5: 顶层 API
- [ ] 更新 __init__.py
- [ ] 实现 Host API（init, malloc, launch_kernel）
- [ ] 实现 generate() 函数

## 关键实现细节

### Kernel 执行

```python
# 需要执行 aiv_num 次（每个 AIV 一次）
for aiv_idx in range(aiv_num):
    ctx = KernelContext(aiv_idx, aiv_num, rank, nranks)
    set_kernel_context(ctx)
    kernel_func(*args)  # 执行 Kernel
    # 收集操作并标记 AIV 索引
```

### MTE 分解

```python
# put_nbi 分解流程
for offset in range(0, size, chunk_size):
    # GM → UB (MTE2)
    copy_gm2ub(ub, src + offset, current_size)
    set_flag(MTE2_MTE3)
    wait_flag(MTE2_MTE3)

    # UB → GM (MTE3)
    copy_ub2gm(dst + offset, ub, current_size)
    set_flag(MTE3_MTE2)
    wait_flag(MTE3_MTE2)
```

### 同步机制

```python
# barrier() 包含两部分
def barrier():
    # 1. 所有 AIV 同步
    record_operation(OP_BARRIER_CORE)
    # 2. 跨 PE 同步
    record_operation(OP_BARRIER)
```

## 注意事项

1. **UB 建模**：UB 是 AICore 内共享的，不是每个 AIV 独有
2. **多 AIV 执行**：需要模拟 16 次执行，每次 get_aiv_idx() 返回不同值
3. **引擎类型**：不同引擎对应不同操作类型，需要显式区分
4. **MTE 分解**：需要显式分解到 copy_gm2ub + copy_ub2gm
5. **地址转换**：用户提供本地地址，NetiDSL 负责转换
6. **拓扑配置**：用户需要显式指定引擎或提供拓扑信息

## 文档管理规则

### 文档结构
所有文档统一放在 `docs/` 目录下，按类型分类：

- **knowledge/** - 知识库：技术原理、架构设计、实现细节
- **guides/** - 开发指南：工具使用、开发流程、最佳实践
- **examples/** - 示例文档：具体案例、对比分析、使用说明

### 文档整合原则
1. **避免重复**：相同主题的内容整合到一个文档
2. **集中管理**：所有文档统一放在 `docs/` 下
3. **分门别类**：按文档类型放入对应子目录
4. **及时归档**：过时文档移到 `archive/` 或直接删除

### 文档命名规范
- 使用大写字母和下划线：`EVENTID_TECHNICAL_REPORT.md`
- 简洁明确：文件名应清楚表达内容
- 英文优先：技术文档使用英文命名

### 新文档创建
创建新文档时，根据内容类型选择目录：
- 技术原理 → `docs/knowledge/`
- 使用指南 → `docs/guides/`
- 示例说明 → `docs/examples/`
7. **同步层次**：barrier() 包含 barrier_core + 跨 PE 同步
