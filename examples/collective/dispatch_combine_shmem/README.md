# dispatch_combine_shmem

该示例用于对齐 SHMEM `dispatch_gmm_combine` 的通信与同步语义, 并在 NetiDSL 前端补充 AIC/AIV 资源占用声明:

1. 阶段语义: `dispatch -> gmm1 -> gmm2 -> combine -> cross_rank_sync`
2. 同步链路:
   - 阶段同步: `sync_all`, `cross_core_set_flag/wait_flag`, `cross_rank_sync`
   - GMM1 显式 HardEvent: `MTE1_MTE2`, `MTE2_MTE1`, `MTE1_M`, `M_MTE1`, `FIX_MTE2`, `MTE2_FIX`, `FIX_M`
   - GMM2 显式 HardEvent: `V_MTE2`, `MTE2_V`, `MTE3_V`, `V_MTE3`, `S_MTE3`
   - 管道屏障: `pipe_barrier(PIPE_ALL/PIPE_V)`
3. 通信流量: 每次分段传输同时记录 `logical_bytes` 与 `actual_bytes`
4. 计算资源:
   - `gmm1 preload` 对齐 SHMEM `block_mmad_preload_fixpipe.h`:
     - `GM->L1(A/B)` -> `OP_COPY_GM2L1`
     - `L1->L0(A/B)` -> `OP_COPY_L12L0`
     - `L0C->GM(Fixpipe)` -> `OP_FIXPIPE_L0C2GM`
   - `gmm2 epilogue` 对齐 SHMEM `block_epilogue_pertoken_swiglu.h`:
     - `GM->UB(C)` -> `OP_COPY_GM2UB`
     - `UB->GM(D/scale)` -> `OP_COPY_UB2GM`
   - `AIC/AIV` 计算本体保持占位 `OP_COMPUTE_STAGE_PH`
5. 流水依赖: 通过显式同步原语表达（`SetFlag/WaitFlag`, `PipeBarrier`, `SyncAll`, `CrossCore*`）, 不使用阶段 token 依赖
6. GMM 细粒度建模:
   - `gmm1` 拆成 `GM->L1` / `L1->L0` / `AIC mmad` / `Fixpipe L0->GM` 四段并显式同步
   - `gmm2` 拆成 `GM->UB` / `AIV vector` / `UB->GM(data)` / `UB->GM(scale)` 四段并显式同步

默认参数:

1. `nranks=4`
2. `aiv_num=4`（每 rank 至少 4 条 AIV 语义泳道）
3. `rank=0`（脚本入口会顺序遍历所有 rank, 仅 rank0 输出基线 trace）

## 运行

```bash
python examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py
```

输出:

- `examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.pb`
