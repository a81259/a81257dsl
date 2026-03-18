# AllGather 集合通信

## 算法说明

AllGather 将所有 PE 的数据收集到每个 PE 上。

**输入**: 每个 PE 有 N 字节数据
**输出**: 每个 PE 有 N×P 字节数据（P 为 PE 数量）

## 实现特点

1. **多 AIV 并行**: 前一半 AIV 写数据，后一半 AIV 读数据
2. **分块传输**: 使用 UB_DMA_MAX_SIZE 分块，避免 UB 溢出
3. **进度信号**: 使用 signal_set 通知传输进度
4. **全局屏障**: 确保所有写操作完成后再读取

## 使用方法

```bash
# 运行示例
python allgather.py

# 运行测试
python test_allgather.py

# 查看 golden 数据
cat golden/operations.txt
```

## Golden 数据

`golden/operations.txt` 包含可读的操作序列，用于人工验证正确性。

## 参考

- references/shmem/examples/allgather/allgather_kernel.cpp
