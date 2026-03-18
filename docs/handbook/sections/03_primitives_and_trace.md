# 03. 原语与 Trace 实现

## 目标与范围
本节描述当前 NetiDSL 的稳定原语集合、L2->L3 分解口径与 Trace 输出链路。  
以代码实现为准: ` netidsl/__init__.py ` 与 ` netidsl/device/primitives/* `。

## 3.1 Primitive 分类

### 1. RMA
- 核心接口: `put/get/put_nbi/get_nbi/quiet`
- 融合接口: `putmem_signal/putmem_signal_nbi`
- 显式引擎接口: `sdma_put_nbi/sdma_get_nbi/sdma_quiet`, `roce_put_nbi/roce_get_nbi/handle_wait`

### 2. Sync
- `barrier_core/barrier_all/barrier`
- `sync_all/sync`
- `fence/pipe_barrier`
- `cross_core_set_flag/cross_core_wait_flag`

### 3. Signal + Wait/Test
- `signal_set/signal_add/signal_fetch/signal_wait_until`
- `wait_until/test`（单地址基础族）

### 4. Address/Team
- `peer_ptr`
- `team_my_pe/team_n_pes/team_translate_pe/team_pe_mapping`

### 5. Memory Scalar
- `gm_store/gm_load/cache_line_invalidate`
- `int_p/int_g/long_p/long_g/float_p/float_g`

### 6. Dispatch+Combine 辅助
- `cross_rank_sync`
- 语义链路: `gm_store -> cache_line_invalidate -> signal_wait_until`

### 7. 资源声明
- `compute_stage`
- 只记录资源占用与搬移事实, 不承担跨资源依赖编排语义。

## 3.2 L2 -> L3 分解策略

策略定义在 ` netidsl/device/decomposition_policy.py `:
- `full`: 必须有真实 L3 子操作。
- `delegated`: 由内部嵌套 primitive 负责产出 L3。
- `placeholder`: 暂缺真实分解, 但必须显式输出 `OP_<PRIMITIVE>_PH`。

当前关键状态:
1. `OP_PUT_NBI/OP_GET_NBI/OP_QUIET/OP_SIGNAL_*/OP_WAIT_UNTIL/OP_TEST/OP_SYNC_*/OP_BARRIER_*` 为 `full`。
2. `OP_PUTMEM_SIGNAL_NBI`、`OP_CROSS_RANK_SYNC` 为 `delegated`。
3. 仅保留当前已导出的 primitive 族的 placeholder 策略。

## 3.3 Trace 输出链路

1. kernel 执行记录 `Operation`:
   - 字段核心: `level/op_id/parent_op_id/kernel_id/rank/aiv_idx/params`
2. PB 序列化:
   - ` netidsl/codegen/pb_serializer.py `
3. 可读输出:
   - CSV/JSON/HTML 统一从 PB 反序列化再生成
   - ` netidsl/codegen/trace_generator.py `
4. simulator 管线:
   - `PB -> map_operation -> infer_dependencies -> schedule_events`
   - ` netidsl/simulator/pipeline.py `

## 3.4 建模边界

1. 前端 DSL:
   - 记录语义事实（地址、资源、同步事件）。
2. 后端 simulator:
   - 求解依赖、阻塞、排队、时延。
3. 禁止:
   - 通过阶段 token 或 claim 级隐式字段定义跨资源依赖。
