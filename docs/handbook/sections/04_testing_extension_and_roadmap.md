# 04. 测试与路线图

## 4.1 测试策略

当前以三层一致性为主:
1. L2 语义正确。
2. L3 可追溯且不静默缺失。
3. 输出链路（PB/JSON/HTML）一致。

核心约束:
1. 行为变更必须更新单测。
2. 未完整分解时必须显式 placeholder。
3. 所有 L3 记录可回链到 kernel 与 primitive。

## 4.2 重点测试清单

分解与语义:
- ` tests/unit/test_decomposition.py `
- ` tests/unit/test_mte_decomposition.py `
- ` tests/unit/test_rdma_decomposition.py `
- ` tests/unit/test_sdma_rdma.py `
- ` tests/unit/test_signal_operations.py `
- ` tests/unit/test_wait_test_primitives.py `
- ` tests/unit/test_sync_event_contract.py `

策略与可追溯:
- ` tests/unit/test_l3_coverage_policy.py `
- ` tests/unit/test_l3_placeholder_naming.py `
- ` tests/unit/test_trace_serialization.py `

示例与输出:
- ` tests/unit/test_dispatch_combine_shmem_aligned_trace.py `
- ` tests/unit/test_unified_output_pipeline.py `
- ` tests/unit/test_simulator_pipeline_pb.py `

## 4.3 提交前最小验证

```bash
uv run pytest tests/unit -q
uv run python examples/collective/allgather/allgather.py
uv run python examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py
uv run python tools/pb_swimlane_sim.py --input examples/collective/allgather/allgather.pb --output outputs/allgather_swimlane.json
uv run python tools/pb_swimlane_sim.py --input examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.pb --output outputs/dispatch_combine_shmem_swimlane.json
```

## 4.4 当前缺口

1. `compute_stage` 的 AIC/AIV 计算本体仍为占位建模, 尚未做数值侧细分。
2. dispatch+combine 的更多参数组合（更大 `m/k/topk`, 更复杂 rank 映射）仍需扩充回归矩阵。
3. 泳道图 UI 在极端缩放和超大事件量场景仍需继续打磨。

## 4.5 路线图

1. 继续按 SHMEM 示例补齐通信与同步细节, 优先完善 dispatch+combine 的长链路回归。
2. 增加更多跨 rank/多核场景的显式同步契约测试。
3. 收敛文档入口和示例说明, 保持“少接口, 强语义, 强证据”。
