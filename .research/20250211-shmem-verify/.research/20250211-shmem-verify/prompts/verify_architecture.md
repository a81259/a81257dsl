你是 SHMEM 代码架构专家。请验证以下关于 SHMEM 传输 kernel 架构的文档陈述的准确性。

**验证任务**：
1. 验证 RMA 原语的分层结构（put, get, put_nbi, get_nbi, iput, iget）
2. 验证引擎选择优先级（SDMA > MTE > RoCE）
3. 验证 MTE 引擎的分块传输和管道同步机制
4. 验证 SDMA 引擎的多队列支持（最多 40 个）
5. 验证 RDMA 引擎的 RoCE 协议支持
6. 验证关键约束（UB 必需、块数限制 4095、对齐要求 32 字节）

**检查文件**：
- /home/ytxing/netidsl/references/shmem/src/device/gm2gm/shmem_device_rma.hpp
- /home/ytxing/netidsl/references/shmem/src/device/gm2gm/engine/shmem_device_mte.hpp
- /home/ytxing/netidsl/references/shmem/src/device/gm2gm/engine/shmem_device_sdma.hpp
- /home/ytxing/netidsl/references/shmem/src/device/gm2gm/engine/shmem_device_rdma.hpp

**输出格式**：
生成 Markdown 格式的验证报告，包含：
- 每项验证的结果（✓ 正确 / ✗ 错误 / ? 需要澄清）
- 实际代码引用（文件名:行号）
- 发现的差异或需要更正的地方
- 建议的改进

请逐一验证，并在发现错误时给出具体的代码证据。
