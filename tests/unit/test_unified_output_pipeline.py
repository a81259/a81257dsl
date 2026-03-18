"""验证所有可读输出都通过 PB 统一转换。"""

import csv
import re
from pathlib import Path

import netidsl as nl
from netidsl.codegen.pb_serializer import deserialize_trace


def _build_minimal_trace() -> None:
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    src = nl.malloc(1024)
    dst = nl.malloc(1024)

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.put_nbi(dst_buf, src_buf, 64, pe=1, engine='MTE')
        nl.quiet()

    nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)


def test_generate_csv_always_emits_pb(tmp_path: Path):
    _build_minimal_trace()

    csv_path = tmp_path / "trace.csv"
    pb_path = tmp_path / "trace.pb"

    nl.generate(str(csv_path))

    assert pb_path.exists(), "CSV 输出时必须先生成 PB"
    assert csv_path.exists(), "CSV 文件应存在"

    with open(csv_path, newline='') as f:
        rows = list(csv.DictReader(f))
    assert rows, "CSV 应包含数据行"
    assert {'Level', 'KernelID', 'OpID', 'ParentOpID', 'ModelStatus', 'GapReason'}.issubset(rows[0].keys())
    assert all(row['Level'] == 'primitive' for row in rows), "默认 CSV 应为 primitive 视图"
    kid_pattern = re.compile(r'^r\d+_k\d+_v\d+$')
    assert all(row['KernelID'] == '-' or kid_pattern.match(row['KernelID']) for row in rows)
    opid_pattern = re.compile(r'^r\d+_k\d+_v\d+_op\d+$')
    assert all(row['OpID'] == '-' or opid_pattern.match(row['OpID']) for row in rows)

    ops, _ = deserialize_trace(str(pb_path))
    assert len(ops) > 0

    nl.finalize()


def test_generate_json_always_emits_pb(tmp_path: Path):
    _build_minimal_trace()

    json_path = tmp_path / "trace.json"
    pb_path = tmp_path / "trace.pb"

    nl.generate(str(json_path))

    assert pb_path.exists(), "JSON 输出时必须先生成 PB"
    assert json_path.exists(), "JSON 文件应存在"

    ops, _ = deserialize_trace(str(pb_path))
    assert any(op.op_type == 'OP_KERNEL_START' for op in ops)

    nl.finalize()


def test_generate_html_always_emits_pb(tmp_path: Path):
    _build_minimal_trace()

    html_path = tmp_path / "trace.html"
    pb_path = tmp_path / "trace.pb"

    nl.generate(str(html_path))

    assert pb_path.exists(), "HTML 输出时必须先生成 PB"
    assert html_path.exists(), "HTML 文件应存在"

    ops, _ = deserialize_trace(str(pb_path))
    assert any(op.op_type == 'OP_KERNEL_END' for op in ops)

    html_text = html_path.read_text(encoding='utf-8')
    assert 'id="rankFilter"' in html_text
    assert 'id="opTypeFilter"' in html_text
    assert 'id="levelFilter"' in html_text
    assert 'id="kernelFilter"' in html_text
    assert 'id="traceTree"' in html_text
    assert 'id="simConfigPanel"' in html_text
    assert 'id="memoryLayoutList"' in html_text
    assert 'groupByKernel' in html_text
    assert 'renderKernelTree' in html_text
    assert 'renderTraceView' in html_text
    assert 'id="expandAllBtn"' in html_text
    assert 'id="collapseAllBtn"' in html_text
    assert 'id="regexModeToggle"' in html_text
    assert 'id="regexError"' in html_text
    assert re.search(r'r\d+_k\d+_v\d+_op\d+', html_text)
    assert re.search(r'"kernel_id":\s*"r\d+_k\d+_v\d+"', html_text)

    nl.finalize()


def test_generate_no_extension_emits_layered_csv_files(tmp_path: Path):
    _build_minimal_trace()

    base_path = tmp_path / "trace"
    pb_path = tmp_path / "trace.pb"
    kernel_csv = tmp_path / "trace.kernel.csv"
    primitive_csv = tmp_path / "trace.primitive.csv"
    hardware_csv = tmp_path / "trace.hardware.csv"

    nl.generate(str(base_path))

    assert pb_path.exists()
    assert kernel_csv.exists()
    assert primitive_csv.exists()
    assert hardware_csv.exists()

    with open(kernel_csv, newline='') as f:
        kernel_rows = list(csv.DictReader(f))
    with open(primitive_csv, newline='') as f:
        primitive_rows = list(csv.DictReader(f))
    with open(hardware_csv, newline='') as f:
        hardware_rows = list(csv.DictReader(f))

    assert kernel_rows and all(row['Level'] == 'kernel' for row in kernel_rows)
    assert primitive_rows and all(row['Level'] == 'primitive' for row in primitive_rows)
    assert hardware_rows and all(row['Level'] == 'hardware' for row in hardware_rows)

    nl.finalize()
