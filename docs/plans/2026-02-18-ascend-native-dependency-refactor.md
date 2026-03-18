# Ascend 原生依赖模型重构计划

## 背景

当前 NetiDSL 存在两套依赖表达:

1. Ascend 原生同步原语:
   - `SetFlag/WaitFlag`, `PipeBarrier`, `CrossCore*`, `SyncAll`, `signal_wait/test`
2. 框架抽象依赖:
   - `compute_stage(..., deps=..., schedule_by_deps=...)`
   - `resource_claim.depends_on/allow_overlap`

第二套不属于 Ascend 原生编程范式, 需要下线。

## 目标

1. 前端只输出两类事实:
   - 资源占用事实（copy/compute/sync op）
   - 显式同步事实（事件键）
2. 后端只按同步键和 lane 互斥求解依赖。
3. 移除阶段 token 和 claim 业务依赖语义。

## 非目标

1. 不做算子数值正确性建模。
2. 不做 cycle 级拟合。
3. 不在本次引入新的硬件指令集抽象。

## 总体策略

分两阶段推进, 先“语义收敛”, 再“API 清理”。

### Phase 1: 语义收敛（兼容模式）

1. 前端:
   - 保留旧字段解析, 但不再推荐文档使用。
   - 新示例全部改为显式同步原语建模。
2. 后端:
   - 默认仅消费同步键构建跨资源依赖。
   - `deps` 只作为兼容输入, 并输出告警标签 `legacy_dep_used=true`。
3. 测试:
   - 新增“无同步则不依赖”与“同步缺失报错”用例。

### Phase 2: API 清理（严格模式）

1. 去除 `compute_stage` 的调度语义参数:
   - 删除或禁用 `deps/schedule_by_deps`
2. 去除 claim 业务依赖字段:
   - 删除或禁用 `depends_on/allow_overlap`
3. 引入严格检查:
   - 若发现 legacy 字段, 直接抛错并提示替代同步原语。

## 具体任务

### Task 1: 契约冻结与文档修正

1. 更新知识基线文档:
   - `docs/knowledge/SYNC_EVENT_MODEL.md`
   - `docs/knowledge/ASCEND_EXECUTION_PARADIGM.md`
2. 更新用户架构文档:
   - `docs/handbook/sections/02_architecture_and_runtime.md`
   - `docs/NETIDSL_FULL_GUIDE.md`

验收:

1. 文档不再把 token/claim 依赖作为推荐范式。
2. 文档明确 `copyGM2UB -> MTE2`。

### Task 2: 前端 API 收敛

1. `netidsl/device/primitives/compute_trace.py`
   - 拆分“事实记录”和“依赖编排”代码路径。
   - 默认禁用自动插入 stage/claim 依赖事件。
2. `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py`
   - 改用显式同步原语组织流水。

验收:

1. 示例中不存在 `deps/schedule_by_deps/depends_on/allow_overlap`。
2. 泳道依赖边均能映射到同步事件。

### Task 3: 后端求解器收敛

1. `netidsl/simulator/op_mapper.py`
   - 依赖来源限定为:
     - 同步键配对
     - control gate
     - lane 互斥（由 scheduler）
2. `netidsl/simulator/scheduler.py`
   - 保持 DAG 调度, 对缺失同步键给出明确诊断。

验收:

1. 不再因为 trace 顺序自动形成跨资源边。
2. 缺失同步信息时报错可定位。

### Task 4: 测试与回归

1. 新增/更新测试:
   - `tests/unit/test_sync_dependency_solver.py`
   - `tests/unit/test_compute_trace_primitives.py`
   - `tests/unit/test_dispatch_combine_shmem_aligned_trace.py`
2. 回归示例:
   - allgather
   - dispatch_combine_shmem

验收:

1. `uv run pytest tests/unit -q` 全通过。
2. 生成泳道图中不存在“无同步依据的跨资源依赖箭头”。

## 风险与缓解

1. 风险: 旧示例依赖 legacy 字段行为, 一次性删除会破坏回归。
   - 缓解: Phase 1 先保兼容并输出告警。
2. 风险: 显式同步补充不全导致图上看起来“过并行”。
   - 缓解: 增加 SHMEM 对照测试, 用参考代码锁行为。

## DoD

1. 新建模范式只依赖 Ascend 原生同步原语。
2. 旧抽象依赖字段不再用于新功能。
3. 文档, 示例, 后端求解器三处口径一致。
