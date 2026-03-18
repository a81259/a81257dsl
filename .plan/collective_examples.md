# 集合通信 Examples 实现计划

## 目标
参考 references/shmem/examples/allgather 结构，构建新的 examples 架构并实现集合通信功能。

## 目录结构

```
examples/
├── collective/
│   ├── allgather/
│   │   ├── allgather.py          # Neti-DSL 实现
│   │   ├── test_allgather.py     # 单元测试
│   │   ├── golden/               # 参考数据（标准答案）
│   │   │   ├── rank0_output.bin
│   │   │   ├── rank1_output.bin
│   │   │   └── ...
│   │   └── README.md
│   ├── allreduce/
│   ├── broadcast/
│   └── reduce_scatter/
├── basic/
│   ├── 01_rma_operations.py
│   ├── 02_signal_operations.py
│   └── 03_barrier_operations.py
└── advanced/
    ├── 01_mte_decomposition.py
    ├── 02_quiet_complete.py
    └── 03_multi_rank_simulation.py
```

## 实现步骤

### 1. 创建目录结构
```bash
mkdir -p examples/collective/allgather/golden
mkdir -p examples/collective/{allreduce,broadcast,reduce_scatter}
mkdir -p examples/{basic,advanced}
```

### 2. 实现 allgather（优先）
- **allgather.py**: 使用 netidsl 原语实现算法
- **test_allgather.py**: 生成测试数据、验证正确性
- **golden/**: 存放标准答案（不提交到 git，.gitignore）
- **README.md**: 算法说明和使用方法

### 3. 实现其他集合通信
按 allgather 模式实现：allreduce, broadcast, reduce_scatter

### 4. 迁移现有示例
从 examples_old/ 迁移到 basic/ 和 advanced/

## 参考文件
- references/shmem/examples/allgather/allgather_kernel.cpp (算法逻辑)
- references/shmem/examples/allgather/main.cpp (测试流程)
