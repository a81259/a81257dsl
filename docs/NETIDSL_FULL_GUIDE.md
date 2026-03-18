# NetiDSL 全景入口（统一版）

本页作为总入口, 不再维护重复正文。  
现状规则: 以 `knowledge` 为规范基线, 以 `handbook` 为使用和实现说明, 以 `tests/unit` 为行为验收。

## 1. 我是使用者, 从这里开始

1. `docs/handbook/sections/01_usage_and_workflow.md`
2. `docs/handbook/sections/03_primitives_and_trace.md`
3. `examples/README.md`

## 2. 我是开发者, 先看这些

1. `docs/knowledge/ASCEND_EXECUTION_PARADIGM.md`
2. `docs/knowledge/SYNC_EVENT_MODEL.md`
3. `docs/handbook/sections/02_architecture_and_runtime.md`
4. `docs/handbook/sections/04_testing_extension_and_roadmap.md`

## 3. SHMEM 对齐与证据入口

1. `docs/knowledge/shmem_alignment_index.md`
2. `docs/knowledge/dispatch_combine_shmem_alignment.md`
3. `docs/knowledge/MTE_ENGINE_MODELING.md`

## 4. 当前接口状态摘要

1. 公共接口以 `netidsl/__init__.py` 为准。
2. 集合通信建议通过基础原语组合建模, 当前不提供稳定的高阶 collective API 契约。
3. 同步依赖以显式同步原语为准, 不再使用阶段 token 或 claim 级隐式依赖。

## 5. 文档维护约定

1. `docs/plans/` 为历史计划归档, 不作为现状实现依据。
2. 发现文档与代码冲突时, 先修正文档再补测试, 保持同一口径。
