# NetiDSL Examples

## 当前目录状态

### `basic/`（已实现）
- `01_init.py` - `RankRuntime` 初始化、硬件配置、team 创建
- `02_rma.py` - `RankRuntime` 下的多引擎 RMA 与 scoped quiet
- `03_signal.py` - `RankRuntime` 下的信号与显式 wait 假设
- `04_barrier.py` - `RankRuntime` 下的 barrier/team barrier

### `collective/`（当前提供）
- `allgather/` - 多 rank 分离 runtime 的 AllGather 示例
- `dispatch_combine_shmem/` - SHMEM 对齐 dispatch+combine（按 rank 分离 runtime）

> 说明：`allreduce/reduce_scatter/fusion` 等目录在文档中可能被提及，但当前仓库未提供对应可运行示例。

## 运行方式

```bash
source .venv/bin/activate
python examples/basic/01_init.py
python examples/basic/02_rma.py
python examples/basic/03_signal.py
python examples/basic/04_barrier.py
python examples/collective/allgather/allgather.py
python examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py
```

## 输出约定（统一）

示例默认只生成 `.pb`，避免仓库堆积过时产物：
- `examples/basic/02_rma.pb`
- `examples/basic/03_signal.pb`
- `examples/basic/04_barrier.pb`
- `examples/collective/allgather/allgather.pb`
- `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.pb`

如需可读格式，可在本地自行调用：
- `rt.generate("path/base")`（`RankRuntime`）或 `nl.generate("path/base")`（全局上下文）生成 csv/json/html
- `tools/pb_swimlane_sim.py --input <trace.pb> --output <out.json>` 生成仿真结果

## 开发提示

- 新示例建议放入现有分类目录并附最小可运行命令。
- 若示例依赖“规划中 API”，请在文件头标注状态并避免放入默认运行路径。
