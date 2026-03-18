# Dispatch+Combine SHMEM 对齐说明

本文记录 NetiDSL 与 SHMEM `dispatch_gmm_combine` 的对齐口径, 用于示例开发与 trace 校验。

## 1. 对齐目标

1. 保留通信事实: peer 通信方向、分段流量、跨核与跨 rank 同步链。
2. 保留资源占用事实: AIC/AIV 在阶段内对 MTE1/MTE2/MTE3 的占用声明。
3. 不做 out-of-scope 行为: 不还原算子数值计算, 不还原硬件指令级流水。

## 2. 原语映射

| SHMEM 侧 | NetiDSL 侧 | 说明 |
|---|---|---|
| `aclshmem_ptr(addr, pe)` | `peer_ptr(addr, pe)` | 对称地址模板解析到目标 PE 地址 |
| `gm_store` | `gm_store` | 同步计数写入 |
| `gm_dcci` | `cache_line_invalidate` | 缓存可见性建模 |
| `gm_signal_wait_until_eq_for_barrier` | `signal_wait_until(..., assume_*)` | 由 assume 显式声明 wait 结果 |
| `CrossRankSync` | `cross_rank_sync` | 封装跨 rank 屏障动作链 |

## 3. 阶段与资源声明

推荐阶段标签:

1. `dispatch`
2. `gmm1`
3. `gmm2`
4. `combine`
5. `cross_rank_sync`

`compute_stage` 的 `resource_claims` 最小字段:

1. `resource`: 例如 `MTE1/MTE2/MTE3`
2. `engine`: 执行引擎标识
3. `direction`: 数据方向, 例如 `GM->L1`, `L1->L0`, `GM->UB`, `UB->GM`
4. `bytes`: 本次占用对应字节量
5. `scope`: 影响域, 例如 `core_group`, `rank`
6. `phase`: 阶段标签
7. `evidence`: 对齐依据标签（可选但建议）

字段约束:

1. `claim_id` 为可选标识字段, 推荐保留。
2. `depends_on/allow_overlap/deps/schedule_by_deps` 已移除, 禁止使用。

原因:

1. 这些字段属于框架调度抽象, 不是 Ascend 原生同步原语。
2. SHMEM/Ascend 的顺序语义由 `SetFlag/WaitFlag`, `PipeBarrier`, `CrossCore*`, `SyncAll`, `signal_wait` 显式表达。
3. NetiDSL 新范式应只保留“资源事实 + 显式同步事实”。

L3 下钻结果:

1. `MTE` claim 会生成显式硬件搬运事件:
   - `MTE2 + GM->L1` -> `OP_COPY_GM2L1`
   - `MTE2 + GM->UB` -> `OP_COPY_GM2UB`
   - `MTE3 + UB->GM` -> `OP_COPY_UB2GM`
   - `MTE1 + L1->L0` -> `OP_COPY_L12L0`
   - `MTE1 + L0->L1` -> `OP_COPY_L02L1`
2. `AIC/AIV` claim 会生成 `OP_COMPUTE_STAGE_PH` 计算占位事件
3. 因此泳道可直接区分通信搬运路径与计算占位路径

## 3.1 推荐引擎标签（用于泳道）

为避免泳道中出现大量 `OTHER`, 建议使用以下语义引擎标签:

1. `AIC`: AIC 计算阶段语义事件
2. `AIV`: AIV 控制/搬运阶段语义事件
3. `MTE1`: L1<->L0 分层搬运主通道
4. `MTE2`: GM 入向搬运主通道（`GM->L1` / `GM->UB`）
5. `MTE3`: UB->GM 主通道
6. `PIPE`: 跨核/流水同步事件
7. `EVENT`: flag/set/wait 类同步事件
8. `SCALAR`: `gm_load/gm_store/cache_line_invalidate` 标量同步链

## 3.2 GMM preload/epilogue 映射（以 SHMEM 为准）

### GMM preload（`block_mmad_preload_fixpipe.h`）

1. `copyGmToL1A/B` + `MTE2_MTE1`:
   - NetiDSL claim: `resource=MTE2, direction=GM->L1`
   - L3: `OP_COPY_GM2L1`
2. `copyL1ToL0A/B` + `MTE1_M`:
   - NetiDSL claim: `resource=MTE1, direction=L1->L0`
   - L3: `OP_COPY_L12L0`
3. `copyGmToL1S` + `MTE2_FIX`:
   - NetiDSL claim: `resource=MTE2, direction=GM->L1`
   - L3: `OP_COPY_GM2L1`
4. `copyL0CToGm` (Fixpipe) + `M_FIX/FIX_M`:
   - NetiDSL claim: `resource=PIPE_FIX, direction=L0->GM`
   - L3: `OP_FIXPIPE_L0C2GM`

### Epilogue（`block_epilogue_pertoken_swiglu.h` / `block_epilogue_pertoken_row.h`）

1. `copyGmToUbC` + `V_MTE2/MTE2_V`:
   - NetiDSL claim: `resource=MTE2, direction=GM->UB`
   - L3: `OP_COPY_GM2UB`
2. UB 向量计算（Cast/Muls/Exp/Div/Quant）+ `S_V/V_S`:
   - NetiDSL claim: `resource=AIV, direction=compute`
   - L3: `OP_COMPUTE_STAGE_PH`
3. `copyUbToGmD` / `copyUbToGmDequantScale` + `V_MTE3/MTE3_V/S_MTE3`:
   - NetiDSL claim: `resource=MTE3, direction=UB->GM`
   - L3: `OP_COPY_UB2GM`

## 4. 量化流量口径

每次分段通信建议同时记录:

1. `logical_bytes`: 未量化语义口径（例如 FP16）
2. `actual_bytes`: 实际传输口径（例如 INT8 + scale）
3. `scale_bytes`: 量化 scale 的附加字节

预期关系: 至少一部分通信满足 `actual_bytes < logical_bytes`。

## 5. 边界与职责

1. 前端 NetiDSL: 负责记录语义事实与显式同步输入。
2. 后端 simulator: 负责资源冲突、队列与时延求解。
3. 不在前端保证: 指令级 event 排布、cycle 级拟合、数值正确性。

补充约束（Ascend 原生范式）:

1. 默认并发发射, 不允许前端基于“阶段 token”隐式串行化跨资源事件。
2. 只有显式同步事件可以建立跨资源依赖。
