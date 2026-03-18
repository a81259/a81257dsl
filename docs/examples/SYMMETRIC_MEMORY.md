# SHMEM 对称内存模型详解

## 核心概念

### 1. 对称内存地址空间

在 SHMEM 中，**所有 PE 在相同偏移量有相同大小的内存**：

```
PE 0: [heap_base_0 + offset] = 0x1000000 + offset
PE 1: [heap_base_1 + offset] = 0x2000000 + offset  <- 不同的物理地址
PE 2: [heap_base_2 + offset] = 0x3000000 + offset
PE 3: [heap_base_3 + offset] = 0x4000000 + offset
```

**关键点**：虽然物理地址不同，但逻辑上它们代表同一块"对称内存"。

### 2. 地址转换函数 aclshmem_ptr()

**SHMEM 库实现**（`references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:30-45`）：

```cpp
ACLSHMEM_DEVICE __gm__ void *aclshmem_ptr(__gm__ void *ptr, int pe)
{
    // Get Global State
    __gm__ aclshmem_device_host_state_t *device_state = aclshmemi_get_state();
    if (is_host_mem_heap(ptr)) {
        uint64_t host_heap_offset =
            reinterpret_cast<uint64_t>(ptr) - reinterpret_cast<uint64_t>(device_state->host_heap_base);
        uint64_t remote_host_ptr = reinterpret_cast<uint64_t>(device_state->p2p_host_heap_base[pe]) + host_heap_offset;
        return reinterpret_cast<__gm__ void *>(remote_host_ptr);
    }
    // Back to root address
    uint64_t offset = reinterpret_cast<uint64_t>(ptr) - reinterpret_cast<uint64_t>(device_state->heap_base);
    // Address translate
    uint64_t remote_ptr = reinterpret_cast<uint64_t>(device_state->p2p_device_heap_base[pe]) + offset;
    return reinterpret_cast<__gm__ void *>(remote_ptr);
}
```

**例子**：
- 本地 PE 0 的地址：0x1000000 + 1024 = 0x1000400
- 转换为 PE 1 的地址：0x2000000 + 1024 = 0x2000400（相同偏移）

### 3. put_nbi 的语义

**SHMEM 库实现**（`references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:170-199`）：

```cpp
template <typename T>
ACLSHMEM_DEVICE void aclshmemx_mte_put_nbi(__gm__ T *dst, __gm__ T *src, __ubuf__ T *buf, uint32_t ub_size,
                                           uint32_t elem_size, int pe, uint32_t sync_id)
{
    auto ptr = aclshmem_ptr(dst, pe);
    __gm__ T *remote_ptr = reinterpret_cast<__gm__ T *>(ptr);

    // block_size: dataMove Unit
    uint64_t block_size = ub_size / sizeof(T) * sizeof(T);
    uint64_t remain = (elem_size * sizeof(T)) % block_size;

    uint64_t repeat_times = (elem_size * sizeof(T)) / block_size;
    uint64_t repeat_elem = block_size / sizeof(T);
    uint64_t loop_times = remain > 0 ? repeat_times + 1 : repeat_times;
    for (uint64_t i = 0; i < repeat_times; i++) {
        aclshmemi_copy_gm2ub(buf, src + i * repeat_elem, block_size);
        AscendC::SetFlag<AscendC::HardEvent::MTE2_MTE3>(sync_id);
        AscendC::WaitFlag<AscendC::HardEvent::MTE2_MTE3>(sync_id);
        aclshmemi_copy_ub2gm(remote_ptr + i * repeat_elem, buf, block_size);
        if (i != loop_times - 1) {  // Last PIPE Sync Should be done outside
            AscendC::SetFlag<AscendC::HardEvent::MTE3_MTE2>(sync_id);
            AscendC::WaitFlag<AscendC::HardEvent::MTE3_MTE2>(sync_id);
        }
    }
    if (remain > 0) {
        aclshmemi_copy_gm2ub(buf, src + repeat_times * repeat_elem, remain);
        AscendC::SetFlag<AscendC::HardEvent::MTE2_MTE3>(sync_id);
        AscendC::WaitFlag<AscendC::HardEvent::MTE2_MTE3>(sync_id);
        aclshmemi_copy_ub2gm(remote_ptr + repeat_times * repeat_elem, buf, remain);
    }
    // ... (remain handling)
}
```

**API 签名**（`references/shmem/include/device/gm2gm/engine/shmem_device_mte.h:92-105`）：

```cpp
/**
 * @brief Asynchronous interface. Copy contiguous data on local PE to symmetric address on the specified PE.
 *
 * @param dst               [in] Pointer on Symmetric memory of the destination data.
 * @param src               [in] Pointer on local device of the source data.
 * @param buf               [in] Pointer on local UB.
 * @param ub_size           [in] The size of temp Buffer on UB. (In Bytes)
 * @param elem_size         [in] Number of elements in the destination and source arrays.
 * @param pe                [in] PE number of the remote PE.
 * @param sync_id           [in] ID used to sync pipeline.
 */
template <typename T>
ACLSHMEM_DEVICE void aclshmemx_mte_put_nbi(__gm__ T *dst, __gm__ T *src, __ubuf__ T *buf, uint32_t ub_size,
                                           uint32_t elem_size, int pe, uint32_t sync_id);
```

**参数含义**：
- `dst`: **本地地址**（对称内存中的本地地址）
- `src`: **本地地址**（本地 GM 中的源数据）
- `pe`: **目标 PE 号**
- 操作：将 `src` 的数据写入到 PE `pe` 的对称内存中的 `dst` 位置

**实际流程**：
1. 计算 `dst` 的偏移：`offset = dst - heap_base`
2. 转换为远端地址：`remote_dst = p2p_heap_base[pe] + offset`
3. 将 `src` 的数据写入 `remote_dst`

### 4. get_nbi 的语义

**SHMEM 库实现**（`references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:47-59`）：

```cpp
template <typename T>
ACLSHMEM_DEVICE void aclshmemx_mte_get_nbi(__gm__ T *dst, __gm__ T *src, __ubuf__ T *buf, uint32_t ub_size,
                                           uint32_t elem_size, int pe, uint32_t sync_id)
{
    auto ptr = aclshmem_ptr(src, pe);
    __gm__ T *remote_ptr = reinterpret_cast<__gm__ T *>(ptr);

    // block_size: dataMove Unit
    uint64_t block_size = ub_size / sizeof(T) * sizeof(T);
    uint64_t remain = (elem_size * sizeof(T)) % block_size;

    uint64_t repeat_times = (elem_size * sizeof(T)) / block_size;
    uint64_t repeat_elem = block_size / sizeof(T);
    // ... (similar loop structure as put_nbi)
}
```

**API 签名**（`references/shmem/include/device/gm2gm/engine/shmem_device_mte.h:86-89`）：

```cpp
/**
 * @brief Asynchronous interface. Copy contiguous data on the specified PE to local PE.
 */
template <typename T>
ACLSHMEM_DEVICE void aclshmemx_mte_get_nbi(AscendC::GlobalTensor<T> dst, AscendC::GlobalTensor<T> src,
                                           AscendC::LocalTensor<T> buf, const non_contiguous_copy_param &copy_params,
                                           int pe, uint32_t sync_id);
```

**参数含义**：
- `dst`: **本地地址**（本地 GM 中的目标地址）
- `src`: **本地地址**（对称内存中的本地地址，但数据来自 PE `pe`）
- `pe`: **源 PE 号**
- 操作：从 PE `pe` 的对称内存中的 `src` 位置读取数据到本地 `dst`

**实际流程**：
1. 计算 `src` 的偏移：`offset = src - heap_base`
2. 转换为远端地址：`remote_src = p2p_heap_base[pe] + offset`
3. 从 `remote_src` 读取数据到本地 `dst`

## AllGather 中的应用

### Phase 1: 写入（每个 rank 往自己的对称内存写）

```cpp
// Rank 0 执行
aclshmemx_mte_put_nbi(
    symm_buf + 0 * size,      // dst: 本地对称内存地址（偏移 0）
    input_buf,                 // src: 本地输入数据
    tmp_buff,                  // UB 缓冲区
    UB_DMA_MAX_SIZE,
    size,
    0,                         // pe=0: 写入到 PE 0 的对称内存
    EVENT_ID0
);

// Rank 1 执行
aclshmemx_mte_put_nbi(
    symm_buf + 0 * size,      // dst: 本地对称内存地址（偏移 0）
    input_buf,                 // src: 本地输入数据
    tmp_buff,
    UB_DMA_MAX_SIZE,
    size,
    1,                         // pe=1: 写入到 PE 1 的对称内存
    EVENT_ID0
);
```

**结果**：
- PE 0 的对称内存 [0, size) 包含 Rank 0 的数据
- PE 1 的对称内存 [0, size) 包含 Rank 1 的数据

### Phase 2: 读取（每个 rank 从所有 rank 的对称内存读）

```cpp
// Rank 0 执行，读取 Rank 1 的数据
aclshmemx_mte_get_nbi(
    output_buf + 1 * size,    // dst: 本地输出缓冲区（偏移 size）
    symm_buf + 0 * size,      // src: 对称内存地址（偏移 0）
    tmp_buff,
    UB_DMA_MAX_SIZE,
    size,
    1,                        // pe=1: 从 PE 1 的对称内存读取
    EVENT_ID0
);
```

**实际流程**：
1. `symm_buf + 0 * size` 在 Rank 0 本地是 0x1000000
2. 转换为 PE 1 的地址：0x2000000（PE 1 的对称内存基址）
3. 从 PE 1 的 0x2000000 读取数据到本地 output_buf

## 内存布局（不浪费）

**关键发现**：本地 GM 中**不存在**对应远端 PE 的位置！

### 内存分配方式

每个 PE 的 GM 中只有**本地对称内存**：

```
PE 0 的 GM:
  [0x1000000, 0x1000000 + heap_size) = 本地对称内存（PE 0 的数据）

PE 1 的 GM:
  [0x2000000, 0x2000000 + heap_size) = 本地对称内存（PE 1 的数据）

PE 2 的 GM:
  [0x3000000, 0x3000000 + heap_size) = 本地对称内存（PE 2 的数据）
```

**没有浪费**：每个 PE 的 GM 只存储自己的对称内存，不存储其他 PE 的副本。

### 地址转换的真实含义

```cpp
// SHMEM 维护的映射表
p2p_device_heap_base[0] = 0x1000000  // PE 0 的对称内存基址
p2p_device_heap_base[1] = 0x2000000  // PE 1 的对称内存基址
p2p_device_heap_base[2] = 0x3000000  // PE 2 的对称内存基址
```

当 PE 0 执行 `put_nbi(symm_buf + offset, ..., pe=1)` 时：
1. `symm_buf + offset` 在 PE 0 本地是 0x1000000 + offset
2. 转换为 PE 1 的地址：`p2p_device_heap_base[1] + offset = 0x2000000 + offset`
3. **通过网络/RDMA 将数据写入到 PE 1 的 GM 中的 0x2000000 + offset**

### AllGather 的真实数据流

```
Phase 1: 写入
  PE 0: 本地数据 → 通过 MTE → PE 0 的对称内存 (0x1000000)
  PE 1: 本地数据 → 通过 MTE → PE 1 的对称内存 (0x2000000)
  PE 2: 本地数据 → 通过 MTE → PE 2 的对称内存 (0x3000000)

Phase 2: 读取
  PE 0: PE 0 的对称内存 (0x1000000) → 本地输出
  PE 0: PE 1 的对称内存 (0x2000000) → 通过网络 → 本地输出
  PE 0: PE 2 的对称内存 (0x3000000) → 通过网络 → 本地输出
```

### 总结

| 概念 | 实际含义 |
|------|---------|
| 对称内存 | 所有 PE 在**相同逻辑偏移**有数据，但存储在各自的 GM 中 |
| 本地地址 | 相对于本地堆基址的偏移 |
| 远端地址 | 通过 `p2p_device_heap_base[pe] + offset` 计算得到 |
| 内存浪费 | **没有浪费**，每个 PE 只存储自己的对称内存 |

## 如何正确访问远端地址

**关键规则**：**不能直接访问远端地址**。必须通过 RMA 操作（put_nbi/get_nbi）。

### 错误的做法

```cpp
// ❌ 错误：直接访问远端地址
__gm__ int32_t *remote_addr = aclshmem_ptr(local_addr, pe);
*remote_addr = 100;  // 这是错的！不能直接写入
```

### 正确的做法

```cpp
// ✅ 正确：使用 RMA 操作
aclshmemx_mte_put_nbi(
    local_addr,      // dst: 本地对称内存地址
    src_data,        // src: 本地数据
    ub_buffer,       // UB 缓冲区
    ub_size,
    elem_size,
    pe,              // 目标 PE
    sync_id
);
```

### 为什么不能直接访问？

1. **远端地址在不同的物理位置**
   - PE 0 的 0x1000000 和 PE 1 的 0x2000000 是不同的物理地址
   - PE 0 的 CPU 不能直接访问 PE 1 的 GM

2. **需要通过网络/RDMA**
   - 直接访问会导致总线错误或数据不一致
   - 必须通过 MTE/SDMA/RDMA 引擎进行网络传输

3. **SHMEM 的设计**
   - `aclshmem_ptr()` 只是**计算**远端地址
   - 不是**访问**远端地址
   - 计算出的地址用于 RMA 操作中

### 实现示例

**SHMEM 库中的实际实现**（`references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp:170-199`）：

```cpp
// 从 SHMEM 源码
template <typename T>
ACLSHMEM_DEVICE void aclshmemx_mte_put_nbi(__gm__ T *dst, __gm__ T *src,
                                           __ubuf__ T *buf, uint32_t ub_size,
                                           uint32_t elem_size, int pe, uint32_t sync_id)
{
    // 第 1 步：计算远端地址
    auto ptr = aclshmem_ptr(dst, pe);
    __gm__ T *remote_ptr = reinterpret_cast<__gm__ T *>(ptr);

    // 第 2 步：通过 MTE 引擎进行数据传输
    // 不是直接访问 remote_ptr，而是通过 copy_gm2ub 和 copy_ub2gm
    aclshmemi_copy_gm2ub(buf, src, block_size);           // 本地 → UB
    aclshmemi_copy_ub2gm(remote_ptr, buf, block_size);    // UB → 远端
}
```

**关键点**：
1. `aclshmem_ptr(dst, pe)` 只是**计算**远端地址，不访问
2. 实际数据传输通过 `aclshmemi_copy_gm2ub` 和 `aclshmemi_copy_ub2gm` 完成
3. 这两个函数内部使用 MTE 引擎进行网络传输

### 总结

| 操作 | 方式 | 说明 |
|------|------|------|
| 计算远端地址 | `aclshmem_ptr(addr, pe)` | 只是计算，不访问 |
| 访问远端数据 | `put_nbi()` / `get_nbi()` | 通过 RMA 操作 |
| 直接访问 | ❌ 不允许 | 会导致错误 |

## 地址转译层（Address Translation Layer）

**是的，SHMEM 在真实内存地址上做了一层转译**。

### 三层地址空间

```
┌─────────────────────────────────────────────────────────┐
│ 逻辑地址空间（用户代码看到的）                          │
│ symm_buf + offset                                       │
│ （相同的逻辑偏移，所有 PE 都一样）                      │
└────────────────┬────────────────────────────────────────┘
                 │ aclshmem_ptr(addr, pe)
                 ↓ 地址转译
┌─────────────────────────────────────────────────────────┐
│ 物理地址空间（真实的 GM 地址）                          │
│ PE 0: 0x1000000 + offset                               │
│ PE 1: 0x2000000 + offset                               │
│ PE 2: 0x3000000 + offset                               │
│ （不同的物理地址）                                      │
└────────────────┬────────────────────────────────────────┘
                 │ RMA 操作（put_nbi/get_nbi）
                 ↓ 网络传输
┌─────────────────────────────────────────────────────────┐
│ 实际数据传输（通过 MTE/SDMA/RDMA）                     │
│ 本地 GM ↔ 远端 GM                                       │
└─────────────────────────────────────────────────────────┘
```

### 转译过程

```cpp
// 用户代码（逻辑地址）
__gm__ int32_t *symm_buf = malloc(1024);  // 本地对称内存
aclshmemx_mte_put_nbi(symm_buf, data, ..., pe=1);

// SHMEM 内部转译
// 第 1 步：计算逻辑偏移
uint64_t offset = symm_buf - heap_base;  // 例如：1024

// 第 2 步：转译为物理地址
uint64_t remote_addr = p2p_device_heap_base[1] + offset;
// 如果 p2p_device_heap_base[1] = 0x2000000
// 则 remote_addr = 0x2000000 + 1024 = 0x2001000

// 第 3 步：通过 RMA 操作访问
aclshmemi_copy_gm2ub(buf, data, size);
aclshmemi_copy_ub2gm(remote_addr, buf, size);  // 使用物理地址
```

### 转译表

```cpp
// SHMEM 维护的转译表
struct AddressTranslationTable {
    void *heap_base;                    // 本地堆基址
    void *p2p_device_heap_base[MAX_PE]; // 所有 PE 的堆基址
};

// 转译函数
__gm__ void *aclshmem_ptr(__gm__ void *ptr, int pe) {
    uint64_t offset = ptr - heap_base;
    return p2p_device_heap_base[pe] + offset;
}
```

### 为什么需要转译？

1. **隐藏物理地址差异**
   - 用户代码不需要知道每个 PE 的真实地址
   - 所有 PE 使用相同的逻辑地址

2. **支持灵活的内存布局**
   - 不同 PE 的堆可以在不同的物理位置
   - 转译层可以处理任意的地址映射

3. **简化编程模型**
   - 用户只需要关心逻辑偏移
   - SHMEM 库处理物理地址转换

### 总结

| 层级 | 地址 | 特点 |
|------|------|------|
| 逻辑地址 | symm_buf + offset | 所有 PE 相同 |
| 物理地址 | 0x1000000/0x2000000/... | 每个 PE 不同 |
| 转译函数 | aclshmem_ptr() | 逻辑 → 物理 |
| 访问方式 | RMA 操作 | 通过网络传输 |

**关键洞察**：SHMEM 的对称内存是通过**地址转译层**实现的虚拟化抽象。
