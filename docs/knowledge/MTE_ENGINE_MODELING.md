# MTE1/MTE2/MTE3 建模口径

本文给出 NetiDSL 当前采用的 MTE 建模口径, 目标是与 SHMEM `dispatch_gmm_combine` 的可观测行为保持一致。

## 1. 口径矩阵

| 引擎 | 关注的数据路径 | NetiDSL `resource_claim` 建议写法 | 下钻 L3 |
|---|---|---|---|
| MTE1 | L1<->L0 分层搬运 | `resource=MTE1, direction=L1->L0/L0->L1` | `OP_COPY_L12L0/OP_COPY_L02L1` |
| MTE2 | GM 入向搬运 | `resource=MTE2, direction=GM->L1/GM->UB` | `OP_COPY_GM2L1/OP_COPY_GM2UB` |
| MTE3 | GM 出向搬运 | `resource=MTE3, direction=UB->GM` | `OP_COPY_UB2GM` |
| PIPE_FIX | L0C->GM 的 Fixpipe 出数 | `resource=PIPE_FIX, direction=L0->GM` | `OP_FIXPIPE_L0C2GM` |

备注:
1. AIC/AIV 计算本体仍允许使用 `OP_COMPUTE_STAGE_PH` 占位。
2. `resource_claim` 的 `engine` 字段建议与 `resource` 保持一致, 便于泳道分组和后端资源竞争建模。

## 2. SHMEM 证据片段

1. MTE get/put 通信链核心是 `gm2ub + ub2gm` + `MTE2_MTE3/MTE3_MTE2` 同步:
   - `references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:62`
   - `references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:65`
   - `references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:67`
2. `dispatch_gmm_combine` preload 中存在 `copyGmToL1` 和 `copyL1ToL0` 的分层流水:
   - `references/shmem/examples/dispatch_gmm_combine/include/block_mmad_preload_fixpipe.h:193`
   - `references/shmem/examples/dispatch_gmm_combine/include/block_mmad_preload_fixpipe.h:286`
3. epilogue 中存在 `copyGmToUb` 与 `copyUbToGm` 的 V/MTE2/MTE3 协同:
   - `references/shmem/examples/dispatch_gmm_combine/include/block_epilogue_pertoken_swiglu.h:205`
   - `references/shmem/examples/dispatch_gmm_combine/include/block_epilogue_pertoken_swiglu.h:265`

## 3. NetiDSL 代码落点

1. claim->L3 映射:
   - `netidsl/device/primitives/compute_trace.py`
2. 泳道引擎归类:
   - `netidsl/simulator/op_mapper.py`
3. dispatch+combine 对齐示例:
   - `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py`
