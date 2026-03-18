# NetiDSL

> 面向 NPU 通信行为建模的 DSL: 用统一语义描述通信原语, 并生成可追溯、可分析的多层 Trace。

![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)
![Trace](https://img.shields.io/badge/trace-pb%20%7C%20csv%20%7C%20json%20%7C%20html-1f6f78)
![Model](https://img.shields.io/badge/model-L1%20Kernel%20%2F%20L2%20Primitive%20%2F%20L3%20Hardware-5A4FCF)

## 项目简介

NetiDSL 的目标不是复刻算子计算过程, 而是为通信行为提供一套可表达、可验证、可定位性能问题的建模语言。
它聚焦 SHMEM 风格语义在 NPU 执行语境下的映射关系: 用户在原语层写下“做什么”, 系统在硬件层落下“实际发生了什么”,
并把整个过程输出为可检查的 Trace 事实。

这使得 NetiDSL 既可用于通信流程设计验证, 也可用于内核阶段划分、同步链路检查和性能归因分析。

## 核心能力

- 通信原语建模: 覆盖 RMA、同步/屏障、信号等待、Team 地址、GM 标量访问等能力。
- 多引擎语义表达: 支持 MTE、SDMA、RDMA 等引擎路径, 并允许按拓扑选择传输引擎。
- 分层 Trace 生成: 统一输出 `pb/csv/json/html`, 可在 `kernel/primitive/hardware` 三个视图间切换。
- 同步行为可追溯: 支持 pipe barrier、cross-core flag、cross-rank sync 等同步路径建模。
- 计算阶段占位建模: 通过 `compute_stage` 记录阶段资源声明, 将通信阶段与计算阶段放在同一时间线上观察。
- rank 级运行时对象: 每个 rank 通过 `create_runtime` 获取独立 `RankRuntime`, 并独立管理生命周期。

## 架构设计

### 分层模型

| 层级 | 含义 | 价值 |
| --- | --- | --- |
| `L0 HostLifecycle` | create_runtime/malloc/launch/generate/finalize | 表达用户可感知的执行流程 |
| `L1 Kernel` | kernel 开始/结束与汇总统计 | 构建默认性能分析窗口 |
| `L2 Primitive` | put/get/signal/barrier/quiet 等原语语义 | 表达意图与接口契约 |
| `L3 HardwareOp` | copy/post/poll/set/wait/cache 等硬件事实 | 作为最终事实源用于定位问题 |

默认性能分析窗口为 `kernel_start -> kernel_end`。

### 模块边界

- `netidsl/core/`: 配置、操作抽象、Buffer 定义。
- `netidsl/host/`: rank 级 `RankRuntime` 封装与 `HostContext` 状态管理。
- `netidsl/device/`: Kernel 执行器、原语实现、引擎分发。
- `netidsl/hardware/`: 地址转换、内存操作、事件与 RDMA 硬件操作抽象。
- `netidsl/codegen/`: PB 序列化与 CSV/JSON/HTML 可读输出。

### 命名约定

- 组件模块名保留为 `simulator`（目录: `netidsl/simulator/`）。
- 每个 rank 运行时入口统一为 `create_runtime`，通信引擎与同步语义在 kernel 原语调用时显式给出。
- simulator 时延参数位于 `netidsl/simulator/30-simulation-timing.toml`（配置域为 `[simulation]`）。

## 建模边界与原则

NetiDSL 关注:

- `GM/UB` 层次与数据搬移行为。
- `MTE/SDMA/RDMA` 的通信引擎语义。
- AIV 并行、跨核与跨 rank 同步过程。
- 原语到硬件操作的可追溯映射。

NetiDSL 不关注:

- 算子数值正确性（如 MatMul/Conv 的计算结果）。
- 业务数据语义。
- 电路级硬件实现细节。

设计原则:

- 证据驱动建模: 结论优先对齐 reference 文档与代码。
- 显式同步优先: 同步依赖通过原语显式表达, 避免隐式阶段 token。
- L3 单一事实源: 底层事实只记录一次, 上层视图按需投影。

## 能力总览与映射

- 原语/硬件全量矩阵（含作用说明与证据）:
  - `docs/knowledge/netidsl_primitive_hardware_matrix.html`
- 一页紧凑展示版（便于汇报）:
  - `docs/knowledge/netidsl_primitives_compact_onepage.pptx`

当前公开原语来自 `netidsl/device/primitives/__init__.py` 的 `__all__`。

## Trace 与分析产物

`RankRuntime.generate()` 统一先产出 PB, 再由 PB 反序列化生成可读格式, 保证多输出路径一致性。

典型产物:

- `*.pb`: 机器可读的权威 Trace。
- `*.csv`: 默认 primitive 视角。
- `*.kernel.csv / *.primitive.csv / *.hardware.csv`: 分层视角拆分。
- `*.json`: 结构化分析输入。
- `*.html`: 快速浏览与分享。

## 文档导航

- 全景入口: `docs/NETIDSL_FULL_GUIDE.md`
- 文档中心: `docs/README.md`
- 知识基线:
  - `docs/knowledge/ASCEND_EXECUTION_PARADIGM.md`
  - `docs/knowledge/SYNC_EVENT_MODEL.md`
  - `docs/knowledge/PRIMITIVES.md`
  - `docs/knowledge/MTE_ENGINE_MODELING.md`
  - `docs/knowledge/dispatch_combine_shmem_alignment.md`
- Trace 工具指南: `docs/guides/TRACE_REPL_GUIDE.md`

## 快速开始

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

运行单元测试:

```bash
pytest tests/unit
```

运行示例:

```bash
python examples/basic/01_init.py
python examples/basic/02_rma.py
python examples/basic/03_signal.py
python examples/basic/04_barrier.py
python examples/collective/allgather/allgather.py
```

统一生成输出:

```python
import netidsl as nl

rt = nl.create_runtime(rank=0, nranks=2)
src = rt.malloc(1024, name="src")
dst = rt.malloc(1024, name="dst")

@nl.kernel
def k(s, d):
    nl.put_nbi(d, s, 1024, pe=1, engine="MTE")
    nl.quiet()

rt.launch_kernel(k, args=(src, dst), aiv_num=1)
rt.generate("outputs/demo")
rt.finalize()
```

## 开发与贡献

- 编码规范: Python 3.8+, PEP 8, 公共 API 优先补类型标注。
- 回归要求: 行为改动需补充 `tests/unit` 对应测试。
- 提交建议: `feat: ...` / `fix: ...` / `docs: ...` / `refactor: ...`。

如果你希望扩展原语或同步模型, 建议先阅读 `docs/knowledge/` 下的规范基线文档, 再对照 `references/shmem` 的实现证据推进建模。
