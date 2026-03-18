# SHMEM 对齐基线与代码依据索引

## SHMEM 公共原语清单
- 核心 RMA: `put/get/put_nbi/get_nbi/putmem/getmem`.
- 同步与信号: `quiet/fence/barrier_all/sync_all/signal_wait_until/signal_op`.
- 地址与 team 相关: `my_pe/n_pes/team_*`, `aclshmem_ptr`.

## 参考代码依据
- 设备实现: `references/shmem/src/device`
- 示例用法: `references/shmem/examples`
- 官方手册: `references/CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf`
- NetiDSL 对照文档:
  - `docs/knowledge/PRIMITIVES.md`
  - `docs/knowledge/SYNC_EVENT_MODEL.md`

## NetiDSL 对齐状态
- 已对齐:
  - `put/get/quiet/fence` 的核心 D2D 路径
  - `signal_*`, `barrier_all/sync_all`, `cross_core_*`, `cross_rank_sync` 的语义链路
  - `dispatch_combine_shmem` 的 gmm1/gmm2 显式事件同步建模
- 待持续完善:
  - 更多参数组合下的回归覆盖和可视化细节
- 基线判定以参考代码与示例为先, 文档描述为后.

## 待补齐优先级
1. 按 SHMEM 用例扩充端到端回归矩阵.
2. 对已有 L2 原语持续细化 L3 细节与注释证据.
3. 对齐项保持“代码 + 测试 + 文档”同步更新.

## 交叉引用
- 原语语义基线: `docs/knowledge/PRIMITIVES.md`
- MTE 分工口径: `docs/knowledge/MTE_ENGINE_MODELING.md`
- 同步事件基线: `docs/knowledge/SYNC_EVENT_MODEL.md`
- Ascend 原生编程模型/范式核对: `docs/knowledge/ASCEND_EXECUTION_PARADIGM.md`
- dispatch+combine 对齐: `docs/knowledge/dispatch_combine_shmem_alignment.md`
- 参考仓建模差距与 driver 借鉴: `docs/knowledge/reference_modeling_gap_report.md`
