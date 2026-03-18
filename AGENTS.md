# Repository Guidelines

> 编程哲学：简洁准确。不要增加复杂的机制。

## 终端输出守则
描述性语言使用中文，除非用户使用英文或者要求你使用英文。
输出的所有文件路径与行数要保证用户能够使用ctrl + 左键选取跳转。可使用相对路径节约长度。
终端输出时，不使用中文符号，使用英文符号。（文档输出则按标准规则，忽略这条。）

## NetiDSL 项目定位
- NetiDSL 是 SHMEM 风格通信 DSL，用于建模 NPU 通信行为并生成 trace。
- 目标：高层接口、硬件行为建模、操作追踪、通信模式分析。
- 默认性能分析窗口：`kernel_start -> kernel_end`。

## 工作边界
- 关注：GM/UB、MTE/SDMA/RDMA、AIV 并行、对称内存、原语到硬件操作映射。
- 不关注：实际算子计算逻辑（如 MatMul/Conv）、数据值语义、硬件电路实现细节。

## 参考优先级（强制）s
- 当架构或硬件行为不明确时，必须先对照：
  - `references/shmem/src/device`
  - `references/shmem/examples`
  - `references/CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf`
- 结论优先基于参考代码与用例，其次才是现有文档描述。
- 只做"证据驱动建模", 不做泛化推断

## 执行流程与粒度守则
- 用户体验流程保持一致：
  - 编写 kernel -> 运行 kernel -> kernel 执行 -> kernel 完成 -> 用户获知完成
- 粒度模型：
  - `L0 HostLifecycle`：init/config/launch/wait/notify（体验层，非默认性能层）
  - `L1 Kernel`：kernel 开始/结束与汇总统计
  - `L2 Primitive`：put/get/signal/barrier/quiet 等原语语义
  - `L3 HardwareOp`：copy、post/poll、set/wait flag、pipe barrier、cache flush
- 分析优先级：
  - 正确性：`L3 > L2 > L1`
  - 用户报告：`L1 + L2`
  - 性能定位：先 `L1`，再下钻 `L2/L3`
- 追踪原则：
  - 底层事实只记录一次（硬件层为事实源）
  - 所有记录可追溯到 kernel（`kernel_id` 或等价关联键）
  - 输出视图可切换：`kernel` / `primitive` / `hardware`

## Project Structure & Module Organization
- `netidsl/core/`: config、operation、buffer
- `netidsl/device/`: kernel 执行器、primitives、engines
- `netidsl/hardware/`: address、memory ops、events、rdma ops
- `netidsl/codegen/`: trace generator、protobuf serializer
- `netidsl/host/`: host context
- `tests/unit/`: 主测试目录
- `docs/`, `examples/`, `tools/`: 文档、示例、工具

## Build, Test, and Development Commands
- `uv venv && source .venv/bin/activate`
- `uv pip install -e ".[dev]"`
- `pytest tests/unit`
- `pytest tests/unit/test_decomposition.py -q`
- `python examples/basic/01_init.py`
- `cd netidsl/codegen/proto && protoc --python_out=. trace.proto`

## Coding Style & Naming Conventions
- Python 3.8+，PEP 8，4 空格缩进。
- 新增/修改公共 API 优先补类型标注。
- 命名：`snake_case`（函数/变量/模块），`PascalCase`（类），`UPPER_SNAKE_CASE`（常量）。
- 按层组织代码，避免跨层捷径调用。

## Testing Guidelines
- 使用 `pytest`；测试命名 `tests/unit/test_*.py`。
- 每个行为变更必须更新测试，特别是原语分解、同步语义、引擎选择。
- 测试应确定性、无外部网络/硬件依赖。

## Commit & Pull Request Guidelines
- Commit 风格：`type: summary`（如 `feat:` `fix:` `docs:` `refactor:`）。
- 单次提交聚焦单一逻辑改动。
- PR 至少包含：变更目的、影响路径、测试命令与结果、trace 输出变化说明（若有）。

## Documentation & Repo Hygiene
- 文档统一放在 `docs/`，优先更新已有文档，避免重复新建。
- 文档使用中文除非用户指定。
- 使用 `uv` 管理环境与依赖，不提交本地虚拟环境产物。

## 新增原语最小检查清单
- 对照 `references/shmem/src/device` 与 `references/shmem/examples` 确认语义与执行路径。
- 明确原语所属层级（`L2`）及其到硬件操作（`L3`）的映射关系。
- 确认 trace 字段完整（至少含目标 PE、大小、关键地址/事件信息、kernel 关联）。
- 补齐测试：单元测试 + 至少一条 end-to-end kernel 路径（`tests/unit` 可运行通过）。
- 更新文档状态：在 `README.md`/相关 `docs/knowledge/*` 标注“已实现”或“规划中”。

