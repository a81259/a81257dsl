import csv
import json
from typing import List, Dict, Any
from netidsl.core.operation import Operation

class TraceGenerator:
    """生成操作序列的可读输出"""

    def __init__(self, operations: List[Operation], host_context):
        self.operations = operations
        self.host_context = host_context

    def generate_csv(self, output_path: str, granularity: str = 'all') -> None:
        """生成 CSV 格式的操作序列。

        granularity:
            - 'all': 全部层级
            - 'kernel': 仅 L1 kernel 边界
            - 'primitive': 仅 L2 原语
            - 'hardware': 仅 L3 硬件操作
        """
        filtered_ops = self._filter_operations(granularity)
        with open(output_path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                'Index', 'Rank', 'AIV', 'Level', 'KernelID', 'OpID', 'ParentOpID', 'ModelStatus', 'GapReason',
                'OpType', 'TargetPE', 'Size', 'SrcAddr', 'DstAddr', 'Params'
            ])

            for idx, op in enumerate(filtered_ops):
                row = self._operation_to_row(idx, op)
                writer.writerow(row)

    def generate_json(self, output_path: str) -> None:
        """生成 JSON 格式的操作序列"""
        data = {
            'config': {
                'rank': self.host_context.rank,
                'nranks': self.host_context.nranks,
                'ub_size': self.host_context.hw_config.ub_size,
                'aiv_per_core': self.host_context.hw_config.aiv_per_core,
            },
            'operations': [self._operation_to_dict(op) for op in self.operations],
            'summary': self._generate_summary()
        }

        with open(output_path, 'w') as f:
            json.dump(data, f, indent=2, default=str)

    def generate_html(self, output_path: str) -> None:
        """生成 HTML 格式的操作序列"""
        html = self._generate_html_content()
        with open(output_path, 'w') as f:
            f.write(html)

    def _operation_to_row(self, idx: int, op: Operation) -> List[str]:
        """将操作转换为 CSV 行"""
        rank = op.rank if op.rank is not None else '-'
        aiv = op.aiv_idx if op.aiv_idx is not None else '-'
        level = op.level if op.level else '-'
        kernel_id = op.kernel_id if op.kernel_id else '-'
        op_id = op.op_id if op.op_id else '-'
        parent_op_id = op.parent_op_id if op.parent_op_id else '-'
        model_status = op.model_status if op.model_status else '-'
        gap_reason = op.gap_reason if op.gap_reason else '-'
        op_type = op.op_type

        params = op.params
        pe = params.get('pe', '-')
        size = params.get('size', '-')
        src = self._format_addr(params.get('src', '-'))
        dst = self._format_addr(params.get('dst', '-'))

        extra_params = {k: self._serialize_value(v) for k, v in params.items()
                       if k not in ['pe', 'size', 'src', 'dst']}
        extra_str = json.dumps(extra_params) if extra_params else ''

        return [
            str(idx), str(rank), str(aiv), str(level), str(kernel_id),
            str(op_id), str(parent_op_id), str(model_status), str(gap_reason),
            op_type, str(pe), str(size), src, dst, extra_str
        ]

    def _operation_to_dict(self, op: Operation) -> Dict[str, Any]:
        """将操作转换为字典"""
        return {
            'type': op.op_type,
            'level': op.level,
            'kernel_id': op.kernel_id,
            'op_id': op.op_id,
            'parent_op_id': op.parent_op_id,
            'model_status': op.model_status,
            'gap_reason': op.gap_reason,
            'rank': op.rank,
            'aiv_idx': op.aiv_idx,
            'params': op.params
        }

    def _filter_operations(self, granularity: str) -> List[Operation]:
        """按粒度过滤操作。"""
        valid = {'all', 'kernel', 'primitive', 'hardware'}
        if granularity not in valid:
            raise ValueError(f"Unsupported granularity: {granularity}")
        if granularity == 'all':
            return self.operations
        return [op for op in self.operations if op.level == granularity]

    def _format_addr(self, addr) -> str:
        """格式化地址为虚拟地址（16位十六进制）"""
        if addr == '-':
            return '-'
        if hasattr(addr, 'addr'):  # Buffer 对象
            virtual_addr = addr.addr - self.host_context.heap_base
            return f"0x{virtual_addr:016x}"
        if isinstance(addr, int):
            # GM 地址转换为虚拟地址
            if addr >= self.host_context.heap_base:
                virtual_addr = addr - self.host_context.heap_base
                return f"0x{virtual_addr:016x}"
            # UB 地址保持不变
            return f"0x{addr:016x}"
        if isinstance(addr, str):
            try:
                addr_int = int(addr)
                if addr_int >= self.host_context.heap_base:
                    virtual_addr = addr_int - self.host_context.heap_base
                    return f"0x{virtual_addr:016x}"
                return f"0x{addr_int:016x}"
            except ValueError:
                return addr
        return str(addr)

    def _serialize_value(self, value) -> Any:
        """序列化值为 JSON 兼容格式（16位十六进制）"""
        if hasattr(value, 'addr'):  # Buffer 对象
            virtual_addr = value.addr - self.host_context.heap_base
            return f"0x{virtual_addr:016x}(size={value.size})"
        if isinstance(value, int):
            if value > 255:
                if value >= self.host_context.heap_base:
                    virtual_addr = value - self.host_context.heap_base
                    return f"0x{virtual_addr:016x}"
                return f"0x{value:016x}"
            return value
        return str(value)

    def _generate_summary(self) -> Dict[str, Any]:
        """生成操作统计摘要"""
        summary = {
            'total_operations': len(self.operations),
            'operation_types': {},
            'rank_distribution': {},
            'aiv_distribution': {},
            'pe_distribution': {}
        }

        for op in self.operations:
            # 操作类型统计
            op_type = op.op_type
            summary['operation_types'][op_type] = summary['operation_types'].get(op_type, 0) + 1

            # Rank 分布
            rank = op.rank if op.rank is not None else -1
            summary['rank_distribution'][rank] = summary['rank_distribution'].get(rank, 0) + 1

            # AIV 分布
            aiv = op.aiv_idx if op.aiv_idx is not None else -1
            summary['aiv_distribution'][aiv] = summary['aiv_distribution'].get(aiv, 0) + 1

            # PE 分布
            params = op.params
            pe = params.get('pe', -1)
            if pe != -1:
                summary['pe_distribution'][pe] = summary['pe_distribution'].get(pe, 0) + 1

        return summary

    def _generate_html_content(self) -> str:
        """生成 HTML 内容"""
        summary = self._generate_summary()
        payload = []
        for idx, op in enumerate(self.operations):
            row = self._operation_to_row(idx, op)
            payload.append({
                'index': row[0],
                'rank': row[1],
                'aiv': row[2],
                'level': row[3],
                'kernel_id': row[4],
                'op_id': row[5],
                'parent_op_id': row[6],
                'model_status': row[7],
                'gap_reason': row[8],
                'op_type': row[9],
                'target_pe': row[10],
                'size': row[11],
                'src': row[12],
                'dst': row[13],
                'params': row[14],
            })
        payload_json = json.dumps(payload, ensure_ascii=False)
        op_types = "".join(
            f"<li>{op_type}: {count}</li>"
            for op_type, count in sorted(summary['operation_types'].items())
        )
        total_buffer_bytes = sum(buf.size for buf in self.host_context.buffers)
        memory_preview_rows = []
        for idx, buf in enumerate(self.host_context.buffers[:8]):
            v_start = buf.addr - self.host_context.heap_base
            v_end = v_start + buf.size
            name = getattr(buf, 'name', None) or f"buffer_{idx}"
            memory_preview_rows.append(
                f"<li>{name}: 0x{v_start:05x}-0x{v_end:05x} ({buf.size} B)</li>"
            )
        if len(self.host_context.buffers) > 8:
            memory_preview_rows.append(f"<li>... ({len(self.host_context.buffers) - 8} more)</li>")
        memory_preview_html = "".join(memory_preview_rows) if memory_preview_rows else "<li>No buffers</li>"
        rank_base_rows = []
        for rank in range(min(self.host_context.nranks, 6)):
            rank_base = self.host_context.p2p_heap_bases.get(rank, self.host_context.heap_base)
            rank_base_rows.append(f"<li>Rank {rank}: 0x{rank_base:016x}</li>")
        rank_base_html = "".join(rank_base_rows)
        if self.host_context.nranks > 6:
            rank_base_html += f"<li>... ({self.host_context.nranks - 6} more)</li>"
        return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <title>NetiDSL Trace Viewer</title>
  <style>
    :root {{
      --bg: #fbf8ef;
      --panel: #fffdf7;
      --ink: #1f1f1f;
      --muted: #6d6a62;
      --accent: #1f6f78;
      --line: #d9d2c3;
      --chip: #efe7d8;
    }}
    body {{
      margin: 0;
      font-family: "IBM Plex Sans", "Noto Sans SC", sans-serif;
      background: radial-gradient(circle at 20% 20%, #fffdf8, var(--bg));
      color: var(--ink);
    }}
    .wrap {{
      max-width: 1720px;
      margin: 0 auto;
      padding: 20px 24px;
    }}
    .layout {{
      display: grid;
      grid-template-columns: 320px minmax(680px, 1fr) 300px;
      gap: 14px;
      align-items: start;
    }}
    #leftColumn {{
      position: sticky;
      top: 12px;
      align-self: start;
    }}
    .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 14px 16px;
      margin-bottom: 14px;
      overflow: hidden;
    }}
    .floating {{
      position: sticky;
      top: 12px;
    }}
    .floating-secondary {{
      position: sticky;
      top: 250px;
    }}
    .side-title {{
      margin: 0 0 8px 0;
      font-size: 14px;
      color: var(--accent);
    }}
    .nav-links {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .nav-links a {{
      text-decoration: none;
      color: var(--ink);
      background: #fff;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 8px 10px;
      font-size: 13px;
    }}
    .nav-links a:hover {{
      border-color: var(--accent);
      color: var(--accent);
    }}
    .meta {{
      display: flex;
      gap: 16px;
      flex-wrap: wrap;
      color: var(--muted);
      font-size: 14px;
    }}
    .filters {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 10px;
      align-items: end;
    }}
    label {{
      display: block;
      font-size: 12px;
      color: var(--muted);
      margin-bottom: 4px;
    }}
    .checkbox-row {{
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 6px;
      color: var(--muted);
      font-size: 12px;
    }}
    .checkbox-row input {{
      width: auto;
    }}
    select, input, button {{
      width: 100%;
      box-sizing: border-box;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 8px;
      font-size: 13px;
      background: #fff;
      color: var(--ink);
    }}
    button {{
      cursor: pointer;
      background: var(--accent);
      color: #fff;
      border-color: var(--accent);
      white-space: nowrap;
    }}
    .stat {{
      color: var(--muted);
      font-size: 13px;
    }}
    .error-text {{
      color: #b00020;
      font-size: 12px;
      margin-top: 4px;
    }}
    details {{
      border: 1px solid var(--line);
      border-radius: 10px;
      margin-bottom: 10px;
      background: #fff;
    }}
    summary {{
      cursor: pointer;
      padding: 10px 12px;
      font-weight: 600;
      color: var(--accent);
    }}
    .ops {{
      border-top: 1px dashed var(--line);
      padding: 8px 10px 12px;
    }}
    .kernel-box {{
      margin-bottom: 10px;
    }}
    .primitive-box {{
      margin: 8px 0 8px 12px;
      border-color: #e6dfd2;
    }}
    .hardware-list {{
      margin-left: 10px;
    }}
    .op-item {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 8px;
      margin: 8px 0;
      background: #fffefb;
      font-size: 12px;
      line-height: 1.5;
    }}
    .level-title {{
      font-size: 12px;
      font-weight: 700;
      margin: 6px 0;
      letter-spacing: 0.3px;
      text-transform: uppercase;
    }}
    .level-title.l2 {{
      color: #6d597a;
    }}
    .level-title.l3 {{
      color: #b56576;
    }}
    .level-badge {{
      display: inline-block;
      border-radius: 6px;
      padding: 1px 6px;
      margin-right: 6px;
      font-size: 10px;
      font-weight: 700;
      color: #fff;
    }}
    .level-badge.kernel {{
      background: #355070;
    }}
    .level-badge.primitive {{
      background: #6d597a;
    }}
    .level-badge.hardware {{
      background: #b56576;
    }}
    .op-kernel {{
      border-left: 6px solid #355070;
      background: #f3f7ff;
    }}
    .op-primitive {{
      border-left: 6px solid #6d597a;
      background: #faf5ff;
    }}
    .op-hardware {{
      border-left: 6px solid #b56576;
      background: #fff6f8;
    }}
    .chip {{
      display: inline-block;
      border-radius: 999px;
      background: var(--chip);
      padding: 2px 8px;
      margin-right: 6px;
      font-size: 11px;
      color: var(--muted);
    }}
    .mono {{
      font-family: "IBM Plex Mono", "Fira Code", monospace;
    }}
    .config-list {{
      margin: 6px 0 0 16px;
      padding: 0;
      color: var(--muted);
      font-size: 12px;
      overflow-x: auto;
      overflow-y: hidden;
      padding-bottom: 4px;
    }}
    .config-list li {{
      margin-bottom: 4px;
      white-space: nowrap;
      width: max-content;
      max-width: none;
    }}
    @media (max-width: 1200px) {{
      .layout {{
        grid-template-columns: 1fr;
      }}
      #leftColumn {{
        position: static;
      }}
      .floating, .floating-secondary {{
        position: static;
      }}
    }}
  </style>
</head>
<body>
  <div class="wrap" id="top">
    <div class="layout">
      <aside id="leftColumn">
        <div class="panel" id="leftNav">
          <h3 class="side-title">Navigation</h3>
          <div class="nav-links">
            <a href="#top">Top</a>
            <a href="#traceSummary">Summary</a>
            <a href="#traceTree">Kernel Tree</a>
          </div>
          <div style="margin-top:10px;">
            <button id="expandAllBtn" type="button">Expand All</button>
          </div>
          <div style="margin-top:8px;">
            <button id="collapseAllBtn" type="button">Collapse All</button>
          </div>
        </div>

        <div class="panel" id="simConfigPanel">
          <h3 class="side-title">Simulation Config</h3>
          <ul class="config-list">
            <li>rank: {self.host_context.rank}</li>
            <li>nranks: {self.host_context.nranks}</li>
            <li>aiv_num: {self.host_context.hw_config.aiv_num}</li>
            <li>ub_size: {self.host_context.hw_config.ub_size}</li>
            <li>gm_size: {self.host_context.hw_config.gm_size}</li>
            <li>ub_dma_max_size: {self.host_context.hw_config.ub_dma_max_size}</li>
            <li>multi_rank_simulation: {self.host_context.sim_config.multi_rank_simulation}</li>
            <li>buffers: {len(self.host_context.buffers)} (total {total_buffer_bytes} B)</li>
          </ul>
          <h3 class="side-title" style="margin-top:10px;">Rank Bases</h3>
          <ul class="config-list" id="rankBaseList">{rank_base_html}</ul>
          <h3 class="side-title" style="margin-top:10px;">Memory Layout</h3>
          <ul class="config-list" id="memoryLayoutList">{memory_preview_html}</ul>
        </div>
      </aside>

      <main>
        <div class="panel" id="traceSummary">
          <h1>NetiDSL Trace Viewer</h1>
          <div class="meta">
            <div>Rank: {self.host_context.rank}/{self.host_context.nranks}</div>
            <div>UB: {self.host_context.hw_config.ub_size}</div>
            <div>AIV: {self.host_context.hw_config.aiv_per_core}</div>
            <div>Total Ops: {summary['total_operations']}</div>
          </div>
          <ul>{op_types}</ul>
        </div>

        <p class="stat" id="filterStat">Filtered Ops: 0</p>
        <div id="traceTree"></div>
      </main>

      <aside class="panel floating" id="rightFilters">
        <h3 class="side-title">Filters</h3>
        <div class="filters">
          <div>
            <label for="rankFilter">Rank</label>
            <select id="rankFilter"></select>
          </div>
          <div>
            <label for="opTypeFilter">Op Type</label>
            <select id="opTypeFilter"></select>
          </div>
          <div>
            <label for="levelFilter">Level</label>
            <select id="levelFilter"></select>
          </div>
          <div>
            <label for="kernelFilter">Kernel ID</label>
            <select id="kernelFilter"></select>
          </div>
          <div>
            <label for="keywordFilter">Keyword</label>
            <input id="keywordFilter" placeholder="src/dst/params substring" />
            <div class="checkbox-row">
              <input id="regexModeToggle" type="checkbox" />
              <label for="regexModeToggle" style="margin:0;">Regex mode</label>
            </div>
            <div id="regexError" class="error-text"></div>
          </div>
          <div>
            <button id="resetFilterBtn" type="button">Reset Filter</button>
          </div>
        </div>
      </aside>
    </div>
  </div>

  <script>
    const TRACE_DATA = {payload_json};
    let regexErrorMsg = "";

    function uniq(values) {{
      return [...new Set(values)];
    }}

    function fillSelect(id, values) {{
      const el = document.getElementById(id);
      const options = ['<option value="ALL">ALL</option>']
        .concat(values.sort().map(v => `<option value="${{String(v)}}">${{String(v)}}</option>`));
      el.innerHTML = options.join("");
    }}

    function initFilters() {{
      fillSelect("rankFilter", uniq(TRACE_DATA.map(x => x.rank)));
      fillSelect("opTypeFilter", uniq(TRACE_DATA.map(x => x.op_type)));
      fillSelect("levelFilter", uniq(TRACE_DATA.map(x => x.level)));
      fillSelect("kernelFilter", uniq(TRACE_DATA.map(x => x.kernel_id)));
    }}

    function readFilters() {{
      return {{
        rank: document.getElementById("rankFilter").value,
        opType: document.getElementById("opTypeFilter").value,
        level: document.getElementById("levelFilter").value,
        kernel: document.getElementById("kernelFilter").value,
        keyword: document.getElementById("keywordFilter").value.trim().toLowerCase(),
        regexMode: document.getElementById("regexModeToggle").checked,
      }};
    }}

    function matchFilter(op, f, compiledRegex) {{
      if (f.rank !== "ALL" && String(op.rank) !== f.rank) return false;
      if (f.opType !== "ALL" && op.op_type !== f.opType) return false;
      if (f.level !== "ALL" && op.level !== f.level) return false;
      if (f.kernel !== "ALL" && op.kernel_id !== f.kernel) return false;
      if (f.keyword) {{
        const hayRaw = `${{op.src}} ${{op.dst}} ${{op.params}} ${{op.op_type}}`;
        if (compiledRegex) {{
          if (!compiledRegex.test(hayRaw)) return false;
        }} else {{
          const hay = hayRaw.toLowerCase();
          if (!hay.includes(f.keyword)) return false;
        }}
      }}
      return true;
    }}

    function renderOpCard(op) {{
      const levelLabel = op.level === "kernel" ? "L1" : (op.level === "primitive" ? "L2" : "L3");
      return `
        <div class="op-item op-${{op.level}}">
          <span class="level-badge ${{op.level}}">${{levelLabel}}</span>
          <span class="chip">#${{op.index}}</span>
          <span class="chip">rank=${{op.rank}}</span>
          <span class="chip">aiv=${{op.aiv}}</span>
          <span class="chip">kernel=${{op.kernel_id}}</span>
          <span class="chip">${{op.op_type}}</span>
          <div class="mono">src=${{op.src}} dst=${{op.dst}} size=${{op.size}} pe=${{op.target_pe}}</div>
          <div class="mono">op_id=${{op.op_id}} parent=${{op.parent_op_id}} status=${{op.model_status}}</div>
          <div class="mono">params=${{op.params || "-"}}</div>
        </div>
      `;
    }}

    function groupByKernel(ops) {{
      const kernelMap = new Map();
      for (const op of ops) {{
        const key = op.kernel_id || "NO_KERNEL";
        if (!kernelMap.has(key)) kernelMap.set(key, []);
        kernelMap.get(key).push(op);
      }}
      return [...kernelMap.entries()]
        .sort((a, b) => Number(a[1][0].index) - Number(b[1][0].index));
    }}

    function prettyKernelLabel(kernelId, fallbackRank, fallbackAiv) {{
      // preferred format: r<rank>_k<seq>_v<aiv>
      const m2 = /^r(\\d+)_k(\\d+)_v(\\d+)$/.exec(kernelId || "");
      if (m2) {{
        return kernelId;
      }}
      // kernel_id format: k<seq>-r<rank>-a<aiv>
      const m = /^k(\\d+)-r(\\d+)-a(\\d+)$/.exec(kernelId || "");
      if (m) {{
        return `r${{m[2]}}_k${{m[1]}}_v${{m[3]}}`;
      }}
      if (fallbackRank !== undefined && fallbackAiv !== undefined) {{
        return `r${{fallbackRank}}_k0_v${{fallbackAiv}}`;
      }}
      return String(kernelId || "NO_KERNEL");
    }}

    function renderKernelTree(filteredOps) {{
      const root = document.getElementById("traceTree");
      if (!filteredOps.length) {{
        root.innerHTML = "<div class='panel'>No operations under current filters.</div>";
        return;
      }}

      const kernelGroups = groupByKernel(filteredOps);
      root.innerHTML = kernelGroups.map(([kernelId, kernelOps]) => {{
        const kernelLabel = prettyKernelLabel(kernelId, kernelOps[0]?.rank, kernelOps[0]?.aiv);
        const kernelLevelOps = kernelOps.filter(op => op.level === "kernel");
        const primitiveOps = kernelOps.filter(op => op.level === "primitive");
        const hardwareOps = kernelOps.filter(op => op.level === "hardware");
        const hwByParent = new Map();
        for (const hw of hardwareOps) {{
          const parent = hw.parent_op_id || "__orphan__";
          if (!hwByParent.has(parent)) hwByParent.set(parent, []);
          hwByParent.get(parent).push(hw);
        }}

        const primitiveHtml = primitiveOps.map(pr => {{
          const children = hwByParent.get(pr.op_id) || [];
          return `
            <details class="primitive-box">
              <summary>L2 ${{pr.op_type}} (#${{pr.index}})</summary>
              <div class="ops">
                <div class="level-title l2">L2 Primitive</div>
                ${{renderOpCard(pr)}}
                <div class="hardware-list">
                  <div class="level-title l3">L3 Hardware Children</div>
                  ${{children.length ? children.map(renderOpCard).join("") : "<div class='op-item'>No L3 children.</div>"}}
                </div>
              </div>
            </details>
          `;
        }}).join("");

        const orphanHw = hwByParent.get("__orphan__") || [];
        const orphanHtml = orphanHw.length
          ? `<details class="primitive-box"><summary>L3 Orphan Ops</summary><div class="ops">${{orphanHw.map(renderOpCard).join("")}}</div></details>`
          : "";

        return `
          <details class="kernel-box" open>
            <summary>L1 Kernel ${{kernelLabel}} (ops=${{kernelOps.length}})</summary>
            <div class="ops">
              ${{kernelLevelOps.map(renderOpCard).join("")}}
              ${{primitiveHtml || "<div class='op-item'>No L2 ops.</div>"}}
              ${{orphanHtml}}
            </div>
          </details>
        `;
      }}).join("");
    }}

    function renderTraceView() {{
      const f = readFilters();
      regexErrorMsg = "";
      let compiledRegex = null;
      if (f.regexMode && f.keyword) {{
        try {{
          compiledRegex = new RegExp(f.keyword, "i");
        }} catch (e) {{
          regexErrorMsg = e.message || "Invalid regex";
        }}
      }}
      const filtered = regexErrorMsg
        ? []
        : TRACE_DATA.filter(op => matchFilter(op, f, compiledRegex));
      document.getElementById("regexError").innerText = regexErrorMsg;
      document.getElementById("filterStat").innerText = `Filtered Ops: ${{filtered.length}} / ${{TRACE_DATA.length}}`;
      renderKernelTree(filtered);
    }}

    function bindEvents() {{
      ["rankFilter", "opTypeFilter", "levelFilter", "kernelFilter"].forEach(id => {{
        document.getElementById(id).addEventListener("change", renderTraceView);
      }});
      document.getElementById("keywordFilter").addEventListener("input", renderTraceView);
      document.getElementById("regexModeToggle").addEventListener("change", renderTraceView);
      document.getElementById("resetFilterBtn").addEventListener("click", () => {{
        document.getElementById("rankFilter").value = "ALL";
        document.getElementById("opTypeFilter").value = "ALL";
        document.getElementById("levelFilter").value = "ALL";
        document.getElementById("kernelFilter").value = "ALL";
        document.getElementById("keywordFilter").value = "";
        document.getElementById("regexModeToggle").checked = false;
        document.getElementById("regexError").innerText = "";
        renderTraceView();
      }});
      document.getElementById("expandAllBtn").addEventListener("click", () => {{
        document.querySelectorAll("#traceTree details").forEach(el => {{
          el.open = true;
        }});
      }});
      document.getElementById("collapseAllBtn").addEventListener("click", () => {{
        document.querySelectorAll("#traceTree details").forEach(el => {{
          el.open = false;
        }});
      }});
    }}

    initFilters();
    bindEvents();
    renderTraceView();
  </script>
</body>
</html>"""

    def generate_memory_map(self, output_path: str) -> None:
        """生成内存分配映射 CSV（所有 rank）"""
        with open(output_path, 'w', newline='') as f:
            writer = csv.writer(f)

            # 写入注释行
            f.write("# Memory Layout\n")
            f.write("# Virtual addresses are the same for all ranks\n")
            f.write("# Physical address = Virtual address + Rank base address\n")
            f.write("#\n")
            f.write("# Rank Base Addresses:\n")
            for i in range(self.host_context.nranks):
                rank_base = self.host_context.p2p_heap_bases.get(i, self.host_context.heap_base)
                f.write(f"#   Rank{i}: 0x{rank_base:016x}\n")
            f.write(f"\n")

            # 计算列头
            headers = ['Variable', 'VirtualAddr', 'Size(bytes)'] + [f'Rank{i}' for i in range(self.host_context.nranks)]
            writer.writerow(headers)

            for idx, buf in enumerate(self.host_context.buffers):
                virtual_start = buf.addr - self.host_context.heap_base
                virtual_end = virtual_start + buf.size
                buf_name = getattr(buf, 'name', None) or f'buffer_{idx}'
                row = [
                    buf_name,
                    f'0x{virtual_start:05x}-0x{virtual_end:05x}',
                    f'{buf.size}'
                ]

                # 为每个 rank 添加物理地址
                for rank in range(self.host_context.nranks):
                    rank_base = self.host_context.p2p_heap_bases.get(rank, self.host_context.heap_base)
                    rank_addr = rank_base + (buf.addr - self.host_context.heap_base)
                    row.append(f'0x{rank_addr:016x}')

                writer.writerow(row)
