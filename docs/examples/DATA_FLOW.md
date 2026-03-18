# AllGather 数据流分析

## 对称内存模型

在 SHMEM 中，所有 PE 在**相同偏移量**有相同大小的内存：

```
PE 0: [symm_buf @ 0x100000000000]
PE 1: [symm_buf @ 0x100000000000]  <- 相同地址
PE 2: [symm_buf @ 0x100000000000]
PE 3: [symm_buf @ 0x100000000000]
```

## AllGather 的两阶段数据流

### Phase 1: 写入（前一半 AIV）

每个 rank 往**自己的对称内存**写入本地数据：

```
Rank 0 AIV 0-7: input_buf[0] → symm_buf[0] (pe=0)
Rank 1 AIV 0-7: input_buf[0] → symm_buf[0] (pe=1)
Rank 2 AIV 0-7: input_buf[0] → symm_buf[0] (pe=2)
Rank 3 AIV 0-7: input_buf[0] → symm_buf[0] (pe=3)
```

**关键点**：目标 PE = my_rank（本地写入）

### Phase 2: 读取（后一半 AIV）

每个 rank 从**所有 rank 的对称内存**读取数据：

```
Rank 0 AIV 8-15: symm_buf[0] (pe=0) → output_buf[0]
                 symm_buf[0] (pe=1) → output_buf[1024]
                 symm_buf[0] (pe=2) → output_buf[2048]
                 symm_buf[0] (pe=3) → output_buf[3072]
```

**关键点**：源 PE = 0,1,2,3（远端读取）

## 为什么 CSV 中目标 PE 不显示？

在 Phase 1 中，`pe=my_rank` 意味着：
- 在 Rank 0 上执行时，pe=0（本地）
- 在 Rank 1 上执行时，pe=1（本地）
- ...

**本地操作不需要跨 PE 通信**，所以目标 PE 可能被记录为 None 或省略。

## 正确的 AllGather 实现应该

1. **Phase 1**：每个 rank 往自己的对称内存写（pe=my_rank）
2. **Phase 2**：每个 rank 从所有其他 rank 的对称内存读（pe=0,1,2,...）

NetiDSL 的实现已经正确，只是 CSV 输出中本地操作的目标 PE 被省略了。
