# NetiDSL Docs

本目录面向 NetiDSL 用户与开发者。  
当前文档采用统一口径: 规范结论优先来自 PDF + SHMEM 代码证据, 实现口径以当前仓库代码与单测为准。

## 文档分层

1. 规范基线 (`knowledge/`)
   - Ascend 编程范式与同步模型
   - NetiDSL 原语语义与 SHMEM 对齐证据
   - 参考仓建模差距与 driver 借鉴报告
2. 实操手册 (`handbook/`)
   - 使用、架构、原语、测试与路线图
3. 工具指南 (`guides/`)
   - Trace 工具和调试工作流
4. 示例说明 (`examples/`)
   - 用例解释和对照材料
5. 计划归档 (`plans/`)
   - 历史设计与执行记录, 不作为现状契约

## 推荐阅读顺序

1. `docs/knowledge/ASCEND_EXECUTION_PARADIGM.md`
2. `docs/knowledge/SYNC_EVENT_MODEL.md`
3. `docs/knowledge/PRIMITIVES.md`
4. `docs/knowledge/reference_modeling_gap_report.md`
5. `docs/knowledge/MTE_ENGINE_MODELING.md`
6. `docs/knowledge/dispatch_combine_shmem_alignment.md`
7. `docs/handbook/README.md`
8. `docs/guides/TRACE_REPL_GUIDE.md`

## 维护规则

1. 规范性结论优先基于:
   - `references/CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf`
   - `references/shmem/src/device`
   - `references/shmem/examples`
2. 文档内容必须与当前 `netidsl/` 实现和 `tests/unit/` 一致。
3. 避免重复文档, 优先更新现有文件并在入口页建立跳转。

## 快速入口

1. 手册入口: `docs/handbook/README.md`
2. SHMEM 对齐索引: `docs/knowledge/shmem_alignment_index.md`
3. 全景入口: `docs/NETIDSL_FULL_GUIDE.md`
