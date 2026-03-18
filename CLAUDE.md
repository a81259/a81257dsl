不要老是生成一堆文档给我。简单概括你的结果就行了。
用uv管理python虚拟环境

## 开发原则

### 1. 文档管理
- **集中管理**：把所有知识都分门别类放在 `docs/` 目录下，不要到处放
- **避免重复**：不要老是创建新文件，而是尽可能更新旧文件
- **简洁输出**：简单概括结果就行了，不要生成一堆文档

**文档分类**：
- `docs/knowledge/` - 技术原理、架构设计、实现细节
- `docs/guides/` - 工具使用、开发流程、最佳实践
- `docs/examples/` - 具体案例、对比分析、使用说明

**命名规范**：大写字母+下划线（如 `EVENTID_TECHNICAL_REPORT.md`）

### 2. 架构原则

#### UB 操作必须使用 MTE 引擎（CRITICAL）
- UB（Unified Buffer）是本地高速缓存，只能通过 MTE 引擎访问
- 不存在其他引擎可以直接操作 UB
- GM 可以是本地或远端，但 UB 一定是本地的
- 引擎能力矩阵：
  - GM2UB: ✅ MTE only
  - UB2GM: ✅ MTE only
  - GM2GM (本地): ✅ MTE, SDMA
  - GM2GM (远端): ✅ MTE, RDMA

#### 内存搬移是通信
- 内存搬移（copy_gm2ub, copy_ub2gm, copy_gm2gm）是通信操作
- 本卡内部的内存搬移也要记录到操作序列中
- 这些操作会被分解为底层原语（Layer 1）

### 3. 代码组织
- 项目有两层 netidsl 目录，容易混淆
- 源代码在 `netidsl/` 包目录下
- 测试在 `tests/` 目录下
- 示例在 `examples/` 目录下

## 项目路径结构

**重要：项目有两层 netidsl 目录，容易混淆！**

```
/home/ytxing/netidsl/              # 项目根目录
├── netidsl/                        # Python 包目录（源代码）
│   ├── __init__.py
│   ├── netidsl_core/
│   ├── netidsl_primitives/
│   └── netidsl_codegen/
├── tests/                          # 测试目录
├── examples/                       # 示例目录
├── docs/                           # 文档目录（集中管理）
└── .venv/                          # 虚拟环境
```

## Python 环境配置

1. **激活虚拟环境**：
   ```bash
   source .venv/bin/activate
   ```

2. **运行测试**：
   ```bash
   # 在项目根目录下
   python tests/unit/test_decomposition.py
   ```

3. **运行示例**：
   ```bash
   # 在项目根目录下
   python examples/decomposition_demo.py
   ```

4. **导入路径**：
   - 测试和示例文件需要添加正确的路径：
     ```python
     import sys
     import os
     netidsl_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../netidsl'))
     sys.path.insert(0, netidsl_path)
     import netidsl as nid
     ```

5. **依赖安装**：
   ```bash
   source .venv/bin/activate
   uv pip install protobuf
   ```

6. **重新编译 protobuf**：
   ```bash
   cd netidsl/netidsl_codegen/proto
   protoc --python_out=. netidsl.proto
   ```
