# AllGather 实现对比：NetiDSL vs SHMEM

## 核心差异

### 1. 写入阶段（前一半 AIV）

**SHMEM** (allgather_kernel.cpp:69-107)
```cpp
// 使用 UB 缓冲区
__ubuf__ T *tmp_buff = reinterpret_cast<__ubuf__ T *>(uint64_t(1024 + 32));

// 显式 MTE 操作
aclshmemx_mte_put_nbi(gva_data_gm + ..., input_gm + ..., tmp_buff,
                      copy_ub_size, copy_ub_num, my_rank, EVENT_ID0);

// 显式事件同步
AscendC::SetFlag<AscendC::HardEvent::MTE3_S>(EVENT_ID0);
AscendC::WaitFlag<AscendC::HardEvent::MTE3_S>(EVENT_ID0);

// 显式信号操作
aclshmemx_signal_op(gva_sync_gm + flag_offset, flag, ACLSHMEM_SIGNAL_SET, my_rank);
```

**NetiDSL** (allgather.py:28-44)
```python
# 使用高级 API
nl.put_nbi(symm_buf + my_rank * size + offset + chunk_idx * UB_DMA_MAX_SIZE,
          input_buf + offset + chunk_idx * UB_DMA_MAX_SIZE,
          chunk_size, pe=my_rank, engine='MTE')
nl.quiet()

# 使用高级信号 API
nl.signal_set(sync_buf + flag_offset, chunk_idx + 1, my_rank)
```

**差异**：
- SHMEM 显式管理 UB 缓冲区和事件
- NetiDSL 隐藏 UB 细节，通过 put_nbi 自动分解

---

### 2. 读取阶段（后一半 AIV）

**SHMEM** (allgather_kernel.cpp:110-194)
```cpp
// 使用 Ping-Pong 缓冲区优化
__ubuf__ T *ping_buff = reinterpret_cast<__ubuf__ T *>(uint64_t(1 * 1024 + 32));
__ubuf__ T *pong_buff = reinterpret_cast<__ubuf__ T *>(uint64_t(96 * 1024 + 32));

// 轮询检查进度信号
while (true) {
    for (int group_idx = 0; group_idx < core_group_num; group_idx++) {
        if (*flags_ub1[group_idx] == INT32_MAX) continue;

        // 从 UB 读取进度标志
        aclshmem_int32_get_nbi(flags_ub2[group_idx], gva_sync_gm + ..., 1, x);

        // 检查进度
        int64_t ready_num = *flags_ub2[group_idx] - magic;
        if (ready_num <= 0 || *flags_ub1[group_idx] >= ready_num) continue;

        // 使用 Ping-Pong 缓冲区交替读取
        __ubuf__ T *buf = pingpongId == 0 ? ping_buff : pong_buff;
        aclshmemx_mte_get_nbi(..., buf, ...);
        pingpongId = 1 - pingpongId;
    }
}
```

**NetiDSL** (allgather.py:49-66)
```python
# 简化的顺序读取
if aiv_idx >= core_group_num:
    read_aiv_idx = aiv_idx - core_group_num
    offset = read_aiv_idx * len_per_core

    for pe in range(nranks):
        chunk_idx = 0
        remaining_pe = group_per_num

        while remaining_pe > 0:
            chunk_size = min(remaining_pe, UB_DMA_MAX_SIZE)
            nl.get_nbi(output_buf + pe * size + offset + chunk_idx * UB_DMA_MAX_SIZE,
                      symm_buf + pe * size + offset + chunk_idx * UB_DMA_MAX_SIZE,
                      chunk_size, pe=pe, engine='MTE')
            nl.quiet()

            remaining_pe -= chunk_size
            chunk_idx += 1
```

**差异**：
- SHMEM 使用轮询 + Ping-Pong 缓冲区优化，支持多个 AIV 并行读取不同 PE 的数据
- NetiDSL 使用简化的顺序读取，每个 AIV 按顺序读取所有 PE 的数据

---

### 3. 同步机制

**SHMEM**
- 显式 SetFlag/WaitFlag 事件同步
- 显式 PipeBarrier 管道屏障
- 显式 barrier_core 和 barrier_all

**NetiDSL**
- 隐式事件同步（在 put_nbi/get_nbi 内部）
- 显式 barrier_all 调用
- quiet() 等待所有异步操作

---

### 4. 数据类型支持

**SHMEM**
```cpp
template <typename T>
ACLSHMEM_DEVICE void all_gather_origin(...)
// 支持 int, int32_t, float16_t, bfloat16_t
```

**NetiDSL**
```python
def allgather(input_buf, output_buf, symm_buf, sync_buf, size, aiv_num=16):
    # 类型由 Buffer 对象隐式处理
```

---

### 5. 大数据处理

**SHMEM** (allgather_kernel.cpp:200-223)
```cpp
// 分两个函数处理
void all_gather_big_data(...)  // > 2MB
void all_gather_small_data(...) // <= 2MB

// 大数据分多次迭代处理
int times = (elements + max_gva_num - 1) / max_gva_num;
for (int i = 0; i < times; i++) {
    all_gather_origin(..., (magic + i) * 1024);
}
```

**NetiDSL**
```python
# 统一处理，通过分块传输
while remaining > 0:
    chunk_size = min(remaining, UB_DMA_MAX_SIZE)
    nl.put_nbi(...)
    remaining -= chunk_size
```

---

## 总结

| 方面 | SHMEM | NetiDSL |
|------|-------|---------|
| **抽象级别** | 低级硬件操作 | 高级 DSL |
| **UB 管理** | 显式 | 隐式（自动分解） |
| **事件同步** | 显式 SetFlag/WaitFlag | 隐式（quiet 内部） |
| **读取优化** | Ping-Pong + 轮询 | 简化顺序读取 |
| **大数据处理** | 分函数处理 | 统一分块处理 |
| **代码复杂度** | 高（~200 行） | 低（~70 行） |
| **性能** | 优化（Ping-Pong） | 基础（顺序） |

**结论**：
- NetiDSL 是 SHMEM 的高级抽象，隐藏了硬件细节
- NetiDSL 的 allgather 实现更简洁，但性能优化不如 SHMEM
- 可以在 NetiDSL 中添加 Ping-Pong 缓冲区优化来提升性能
