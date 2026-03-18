# 01. 使用与工作流

本文面向第一次上手 NetiDSL 的用户, 给出从安装, 运行示例, 生成 trace, 到阅读 CSV/HTML 的完整路径。  
所有说明均基于当前代码实现:

- `netidsl/__init__.py`
- `netidsl/host/runtime.py`
- `examples/basic/01_init.py`
- `examples/basic/02_rma.py`
- `examples/basic/03_signal.py`
- `examples/basic/04_barrier.py`
- `examples/collective/allgather/allgather.py`
- `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py`
- `netidsl/codegen/trace_generator.py`

## 1. 安装与环境准备

在仓库根目录执行:

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

验证安装:

```bash
python -c "import netidsl as nl; print('ok')"
```

可选, 执行单元测试确认环境:

```bash
pytest tests/unit
```

## 2. 5 分钟快速上手

推荐直接使用 rank runtime 对象模型。每个 rank 显式创建独立 runtime 并独立管理生命周期:

```python
import netidsl as nl

rt = nl.create_runtime(rank=0, nranks=2)
src = rt.malloc(1024, name="src")
dst = rt.malloc(1024, name="dst")

@nl.kernel
def quickstart(s, d):
    nl.put_nbi(d, s, 1024, pe=1, engine="MTE")
    nl.quiet()

ops = rt.launch_kernel(quickstart, args=(src, dst), aiv_num=1)
print("ops:", len(ops))
rt.generate("outputs/quickstart")
rt.finalize()
```

运行后你会看到:

- `outputs/quickstart.pb`
- `outputs/quickstart.csv`
- `outputs/quickstart.kernel.csv`
- `outputs/quickstart.primitive.csv`
- `outputs/quickstart.hardware.csv`
- `outputs/quickstart.json`
- `outputs/quickstart.html`

## 3. 基础 API 速览

`netidsl/__init__.py` 暴露了用户侧主要入口。默认推荐使用 `create_runtime`/`RankRuntime` 这一组 API。

### 3.1 RankRuntime 生命周期 API

- `nl.create_runtime(rank, nranks, heap_base=None, p2p_heap_bases=None, runtime_config=None)`  
  创建当前 rank 的独立 runtime 对象。
- `runtime.malloc(size, name=None)`  
  在当前 runtime 管理的对称堆上分配内存。
- `runtime.launch_kernel(kernel_func, args, aiv_num=1)`  
  在当前 runtime 对应 rank 上执行 kernel 并返回操作序列。
- `runtime.generate(output_path)`  
  导出 trace 文件（先 PB, 再可读格式）。
- `runtime.finalize()`  
  清理当前 runtime 的激活上下文。

推荐使用链路:

- `create_runtime -> malloc -> launch_kernel -> generate -> finalize`

生命周期边界说明:

- 一个 runtime 对应一个 rank 的完整生命周期: `create_runtime -> malloc -> launch_kernel -> generate -> finalize`。

### 3.2 Kernel 与设备原语

- 装饰器: `@nl.kernel`
- 常用 RMA: `put`, `get`, `put_nbi`, `get_nbi`, `quiet`
- 常用同步: `barrier_core`, `barrier_all`, `signal_set`, `signal_add`, `signal_wait_until`
- 设备上下文查询: `my_pe`, `n_pes`, `get_aiv_idx`, `get_aiv_num`

这些 API 在 `examples/basic/*.py`, `examples/collective/allgather/allgather.py`, `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py` 都有可运行用例。

说明:

- 当前推荐通过基础原语组合建模集合通信语义。
- 以 `netidsl/__init__.py` 导出的稳定 API 为准, 不依赖历史高阶 collective 草稿接口。

地址参数语义（SHMEM 对齐）:

- `put/put_nbi/putmem`: `dst/src` 为调用方视角的对称地址, `pe` 为目标 PE。
- `get/get_nbi/getmem`: `dst/src` 为调用方视角的对称地址, `pe` 为远端源 PE。
- `signal_set/signal_add/signal_fetch`: `sig_addr` 为对称地址模板, `pe` 为信号 owner PE。
- `signal_wait_until`: `sig_addr` 为实际轮询地址, 远端等待时需先 `peer_ptr(sig_addr, pe)`。
- `peer_ptr(addr, pe)`: 输入对称地址模板, 返回目标 PE 地址。

## 4. 运行示例并理解对应场景

### 4.1 RankRuntime 入口模板

```python
import netidsl as nl

rt = nl.create_runtime(rank=0, nranks=2)

@nl.kernel
def k():
    nl.barrier_core()

rt.launch_kernel(k, args=(), aiv_num=1)
rt.generate("outputs/runtime_entry")
rt.finalize()
```

该模板覆盖:

- `create_runtime`
- `launch_kernel`
- `generate`
- `finalize`

### 4.2 点对点 RMA: `examples/basic/02_rma.py`

命令:

```bash
python examples/basic/02_rma.py
```

该示例在 kernel 中组合了:

- 阻塞 `put` / `get`
- 非阻塞 `put_nbi` / `get_nbi`
- 完成同步 `quiet`

在 runtime 对象模型下, 对应调用 `runtime.generate("examples/basic/02_rma")` 产出多种 trace 文件。

### 4.3 信号同步: `examples/basic/03_signal.py`

命令:

```bash
python examples/basic/03_signal.py
```

该示例展示:

- `signal_set`
- `signal_add`
- `signal_wait_until(flag, "EQ", 2)`

### 4.4 屏障同步: `examples/basic/04_barrier.py`

命令:

```bash
python examples/basic/04_barrier.py
```

该示例展示:

- `barrier_core`
- `barrier_all`
- `aiv_num=16` 的并行执行场景

### 4.5 集合通信 allgather: `examples/collective/allgather/allgather.py`

命令:

```bash
python examples/collective/allgather/allgather.py
```

这个示例更接近真实通信流程:

- 前半组 AIV 做写入分片: `put_nbi + quiet + signal_set`
- 后半组 AIV 做读取分片: `barrier_core + signal_wait_until + get_nbi + quiet`
- 使用 `peer_ptr` 访问远端同步地址

此外它还演示了一个额外产物:

- 主 trace: 在 runtime 对象模型下对应 `runtime.generate("examples/collective/allgather/allgather")`
- 内存映射: 通过 `TraceGenerator.generate_memory_map(...)` 额外导出 `allgather_memory_map.csv`

### 4.6 SHMEM 对齐 dispatch+combine: `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py`

命令:

```bash
python examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py
```

该示例展示:

- 分阶段链路: `dispatch -> gmm1 -> gmm2 -> combine -> cross_rank_sync`
- 显式同步: `SetFlag/WaitFlag`, `pipe_barrier`, `cross_core_set_flag/wait_flag`, `sync_all`
- 资源占用声明: `MTE1/MTE2/MTE3/AIC/AIV/PIPE_FIX`
- 输出文件: `dispatch_combine_shmem.pb/csv/json/html`

## 5. Trace 生成规则

规则来自 `netidsl/host/runtime.py` 的 `RankRuntime.generate`（内部复用 `netidsl/__init__.py` 的 `_generate_readable_from_pb`）:

1. 所有可读输出都先经过 `.pb`, 再从 pb 反序列化生成, 避免多条输出链路不一致。
2. 如果 `output_path` 以 `.pb` 结尾, 只输出 pb。
3. 如果以 `.csv` 结尾, 仅输出一个 CSV, 且粒度固定为 `primitive`。
4. 如果以 `.json` 或 `.html` 结尾, 输出对应单文件。
5. 如果不给后缀, 会同时输出:
   - `<base>.pb`
   - `<base>.csv` (primitive)
   - `<base>.kernel.csv`
   - `<base>.primitive.csv`
   - `<base>.hardware.csv`
   - `<base>.json`
   - `<base>.html`

## 6. 如何阅读 CSV 与 HTML

### 6.1 CSV 列定义

`netidsl/codegen/trace_generator.py` 的 `generate_csv` 固定写入以下列:

- `Index`
- `Rank`
- `AIV`
- `Level`
- `KernelID`
- `OpID`
- `ParentOpID`
- `ModelStatus`
- `GapReason`
- `OpType`
- `TargetPE`
- `Size`
- `SrcAddr`
- `DstAddr`
- `Params`

`Level` 对应层级:

- `kernel` -> L1
- `primitive` -> L2
- `hardware` -> L3

命令行快速查看:

```bash
head -n 20 examples/basic/02_rma.primitive.csv
```

### 6.2 粒度过滤

`TraceGenerator.generate_csv(output_path, granularity=...)` 支持:

- `all`
- `kernel`
- `primitive`
- `hardware`

如果参数不在上述集合, 会抛出 `ValueError`。

### 6.3 HTML 阅读方式

HTML 由 `TraceGenerator.generate_html` 生成。当前页面特性包括:

- 左侧导航与配置面板
- Summary 与 Kernel Tree
- 按 rank, op_type, level, kernel, keyword 过滤
- Expand All / Collapse All

打开方式:

```bash
python examples/basic/02_rma.py
open examples/basic/02_rma.html
```

如果没有图形界面, 可在本地浏览器直接打开该文件。

## 7. 推荐日常工作流

下面是一条和当前代码一致的常见路径:

1. 创建 rank runtime  
   调 `rt = nl.create_runtime(rank=..., nranks=...)`。
2. 分配缓冲区  
   用 `rt.malloc(size, name=...)` 标注关键缓冲区名称, 便于后续 memory map/HTML 阅读。
3. 编写 kernel  
   用 `@nl.kernel` 包裹通信逻辑, 组合 `put/get/signal/barrier/quiet` 等原语。
4. 启动执行  
   `ops = rt.launch_kernel(...)`。
5. 导出 trace  
   `rt.generate("outputs/xxx")` 或示例中的路径。
6. 查看结果  
   快速看 `*.primitive.csv`, 需要层级对照时看 `*.kernel.csv` 与 `*.hardware.csv`, 交互浏览看 `*.html`。
7. 收尾  
   `rt.finalize()`。

## 8. 一个最小可复用模板

```python
import netidsl as nl

rt = nl.create_runtime(rank=0, nranks=2)

src = rt.malloc(1024, name="src")
dst = rt.malloc(1024, name="dst")

@nl.kernel
def k(s, d):
    nl.put_nbi(d, s, 1024, pe=1, engine="MTE")
    nl.quiet()

ops = rt.launch_kernel(k, args=(src, dst), aiv_num=1)
print("ops:", len(ops))
rt.generate("outputs/minimal")
rt.finalize()
```

运行:

```bash
python your_script.py
ls -1 outputs/minimal*
```

---

如果你准备扩展到新的原语或集合通信, 建议先从已有 `tests/unit` 与同类 `examples` 入手, 再补齐 trace 验证。
