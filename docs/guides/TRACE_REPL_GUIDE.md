# NetIDSL Trace REPL 使用指南

## 启动 REPL

### 方式 1: 直接启动

```bash
python tools/trace_repl.py
```

### 方式 2: 启动时加载文件

```bash
python tools/trace_repl.py allgather_rank*.pb
```

## 可用命令

### 1. 加载文件

```
netidsl> load allgather_rank0.pb
✓ 加载 rank 0: allgather_rank0.pb (19 个操作)

netidsl> load allgather_rank*.pb
✓ 加载 rank 0: allgather_rank0.pb (19 个操作)
✓ 加载 rank 1: allgather_rank1.pb (19 个操作)
✓ 加载 rank 2: allgather_rank2.pb (19 个操作)
✓ 加载 rank 3: allgather_rank3.pb (19 个操作)
```

### 2. 查看已加载的 rank

```
netidsl> ranks

已加载的 rank (4):
  → Rank 0: 19 个操作
    Rank 1: 19 个操作
    Rank 2: 19 个操作
    Rank 3: 19 个操作
```

### 3. 切换 rank

```
netidsl> switch 1
切换到 rank 1

netidsl> switch 2
切换到 rank 2
```

### 4. 查看基本信息

```
netidsl> info

╔═══ Rank 0 信息 ═══
  版本: 0.1.0
  时间戳: 1770371621
  总 PE 数: 4
  并行核心数: 8
  内存区域: 4
  操作数量: 19
```

### 5. 查看内存区域

```
netidsl> mem

💾 Rank 0 内存区域 (4):
  • local_data      0x01000000 - 0x01000400  size=  1024  type=MEM_GM
  • symm_buffer     0x02000000 - 0x02001000  size=  4096  type=MEM_GM
  • signal_buffer   0x03000000 - 0x03000080  size=   128  type=MEM_GM
  • all_data        0x04000000 - 0x04001000  size=  4096  type=MEM_GM

netidsl> mem 1
💾 Rank 1 内存区域 (4):
  ...
```

### 6. 查看操作列表

```
netidsl> ops

🔄 Rank 0 操作 (19 个):
  [  0] OP_PUT_NBI           seq=0  core=0
  [  1] OP_SIGNAL_OP         seq=1  core=0
  [  2] OP_PUT_NBI           seq=2  core=0
  ...

netidsl> ops 0-5
🔄 Rank 0 操作 (5 个):
  [  0] OP_PUT_NBI           seq=0  core=0
  [  1] OP_SIGNAL_OP         seq=1  core=0
  [  2] OP_PUT_NBI           seq=2  core=0
  [  3] OP_SIGNAL_OP         seq=3  core=0
  [  4] OP_QUIET             seq=4  core=0

netidsl> ops 1
🔄 Rank 1 操作 (19 个):
  ...
```

### 7. 查看操作详情

```
netidsl> show 0

╔═══ Rank 0 操作 [0] ═══
  类型: OP_PUT_NBI
  序列号: 0
  核心: 0
  源地址: local_data+0
          [0x01000000 - 0x01000200]
  目标地址: symm_buffer+0
            [0x02000000 - 0x02000200]
  大小: 512 bytes
  目标 PE: 0
  硬件引擎: ENGINE_SDMA

netidsl> show 0 1
╔═══ Rank 1 操作 [0] ═══
  类型: OP_PUT_NBI
  序列号: 0
  核心: 0
  源地址: local_data+0
          [0x01000000 - 0x01000200]
  目标地址: symm_buffer+1024
            [0x02000400 - 0x02000600]
  大小: 512 bytes
  目标 PE: 1
  硬件引擎: ENGINE_SDMA
```

### 8. 对比不同 rank 的操作

```
netidsl> compare 0

对比操作 [0]:
================================================================================

╔═══ Rank 0 ═══
  类型: OP_PUT_NBI
  src: local_data+0 [0x01000000 - 0x01000200]
  dst: symm_buffer+0 [0x02000000 - 0x02000200]
  size: 512 bytes
  target_pe: 0

╔═══ Rank 1 ═══
  类型: OP_PUT_NBI
  src: local_data+0 [0x01000000 - 0x01000200]
  dst: symm_buffer+1024 [0x02000400 - 0x02000600]
  size: 512 bytes
  target_pe: 1

╔═══ Rank 2 ═══
  类型: OP_PUT_NBI
  src: local_data+0 [0x01000000 - 0x01000200]
  dst: symm_buffer+2048 [0x02000800 - 0x02000a00]
  size: 512 bytes
  target_pe: 2

╔═══ Rank 3 ═══
  类型: OP_PUT_NBI
  src: local_data+0 [0x01000000 - 0x01000200]
  dst: symm_buffer+3072 [0x02000c00 - 0x02000e00]
  size: 512 bytes
  target_pe: 3
```

### 9. 过滤操作

```
netidsl> filter type PUT_NBI

过滤: 类型 = OP_PUT_NBI
  [  0] OP_PUT_NBI
  [  2] OP_PUT_NBI

netidsl> filter pe 1

过滤: target_pe = 1
  [ 13] OP_SIGNAL_WAIT       target_pe=1
  [ 14] OP_GET_NBI           target_pe=1
  [ 15] OP_SIGNAL_WAIT       target_pe=1
  [ 16] OP_GET_NBI           target_pe=1

netidsl> filter sync

过滤: 同步操作
  [  4] OP_QUIET
  [ 17] OP_QUIET
  [ 18] OP_BARRIER
```

### 10. 统计信息

```
netidsl> stats

📊 Rank 0 统计信息:

操作类型分布:
  OP_BARRIER            1 (  5.3%)
  OP_GET_NBI            6 ( 31.6%)
  OP_PUT_NBI            2 ( 10.5%)
  OP_QUIET              2 ( 10.5%)
  OP_SIGNAL_OP          2 ( 10.5%)
  OP_SIGNAL_WAIT        6 ( 31.6%)

同步操作: 3
```

### 11. 退出

```
netidsl> quit
再见！
```

或者按 `Ctrl+D`

## 使用场景

### 场景 1: 调试单个 rank

```bash
python tools/trace_repl.py allgather_rank0.pb
```

```
netidsl> info
netidsl> ops
netidsl> show 0
netidsl> filter sync
```

### 场景 2: 对比多个 rank

```bash
python tools/trace_repl.py allgather_rank*.pb
```

```
netidsl> ranks
netidsl> compare 0
netidsl> compare 5
netidsl> compare 10
```

### 场景 3: 分析特定操作类型

```
netidsl> filter type PUT_NBI
netidsl> show 0
netidsl> show 2
```

## PB 到泳道 JSON 仿真

如果你希望从 `pb` 直接查看 NPU 资源调度流程（含简化时间估算），可以使用：

```bash
python tools/pb_swimlane_sim.py \
  --input examples/collective/allgather/allgather.pb \
  --output outputs/allgather_swimlane.json
```

输出结构：
- `meta`: 数据来源、时间单位
- `lanes`: 资源泳道（`rank + aiv + engine`）
- `events`: 每个硬件事件的 `start_ns/end_ns/duration_ns/deps`
- `summary`: 总时长、关键路径近似、统计信息

时间估算规则（MVP）：
- 使用 `latency + size / bandwidth` 公式推断事件耗时
- 带宽单位统一为 `Gbps`，等价公式为 `latency + size_bytes * 8 / bandwidth_gbps`
- 参数默认由 `netidsl/simulator/30-simulation-timing.toml` 提供
- 主要覆盖 allgather 当前出现的硬件操作类型

### 场景 4: 查找目标 PE

```
netidsl> filter pe 1
netidsl> filter pe 2
netidsl> filter pe 3
```

### 场景 5: 统计分析

```
netidsl> stats
netidsl> switch 1
netidsl> stats
netidsl> switch 2
netidsl> stats
```

## 快捷键

- `Ctrl+D`: 退出
- `Tab`: 命令补全（如果终端支持）
- `↑/↓`: 历史命令（如果终端支持）

## 技巧

### 1. 快速对比所有操作

```bash
for i in {0..18}; do
    echo "compare $i"
done | python tools/trace_repl.py allgather_rank*.pb
```

### 2. 导出统计信息

```bash
echo "stats" | python tools/trace_repl.py allgather_rank0.pb > stats_rank0.txt
```

### 3. 批量查询

```bash
cat <<EOF | python tools/trace_repl.py allgather_rank*.pb
ranks
info
stats
filter sync
quit
EOF
```

## 扩展功能（未来）

- [ ] 导出为 JSON/CSV
- [ ] 生成依赖图
- [ ] 时间线可视化
- [ ] 性能分析
- [ ] 自动检测问题
- [ ] 建议优化方案
