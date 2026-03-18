# PB to JSON Swimlane Simulator Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a backend NPU behavior simulator that reads NetiDSL `.pb` traces (starting from allgather) and outputs a JSON swimlane timeline with estimated scheduling time (`start/end/duration`) per NPU resource lane.

**Architecture:** The simulator is a rule-based discrete-event pipeline: `pb deserialize -> op mapping -> timing estimation -> dependency-aware scheduling -> swimlane JSON`. Lanes are modeled as `rank + aiv + engine`, and duration is estimated by lightweight formulas (`latency + size/bandwidth`) with configurable constants. MVP scope only covers op types already observed in `examples/collective/allgather/allgather.pb`; unknown ops are explicitly marked with fallback timing.

**Tech Stack:** Python 3.8+, existing `netidsl.codegen.pb_serializer`, `pytest`, stdlib (`dataclasses`, `json`, `argparse`, `pathlib`).

**Required execution style:** Follow @superpowers:test-driven-development and @superpowers:verification-before-completion.

---

### Task 1: Bootstrap simulator package and output contract

**Files:**
- Create: `netidsl/simulator/__init__.py`
- Create: `netidsl/simulator/pipeline.py`
- Test: `tests/unit/test_simulator_contract.py`

**Step 1: Write the failing test**

```python
# tests/unit/test_simulator_contract.py
from netidsl.simulator.pipeline import simulate_pb_to_swimlane


def test_simulator_contract_keys():
    data = simulate_pb_to_swimlane("examples/collective/allgather/allgather.pb")
    assert set(data.keys()) == {"meta", "lanes", "events", "summary"}
```

**Step 2: Run test to verify it fails**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_contract.py::test_simulator_contract_keys -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'netidsl.simulator'`.

**Step 3: Write minimal implementation**

```python
# netidsl/simulator/pipeline.py
def simulate_pb_to_swimlane(pb_path: str) -> dict:
    return {
        "meta": {"source_pb": pb_path, "time_unit": "ns", "model_status": "bootstrap"},
        "lanes": [],
        "events": [],
        "summary": {"total_time_ns": 0, "event_count": 0, "lane_count": 0},
    }
```

**Step 4: Run test to verify it passes**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_contract.py::test_simulator_contract_keys -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add tests/unit/test_simulator_contract.py netidsl/simulator/__init__.py netidsl/simulator/pipeline.py
git commit -m "feat: add simulator bootstrap and output contract"
```

### Task 2: Build operation-to-lane mapper for allgather op subset

**Files:**
- Create: `netidsl/simulator/op_mapper.py`
- Test: `tests/unit/test_simulator_op_mapper.py`

**Step 1: Write the failing test**

```python
from netidsl.core.operation import Operation
from netidsl.simulator.op_mapper import map_operation


def test_map_copy_op_to_mte_lane():
    op = Operation("OP_COPY_GM2UB", level="hardware", kernel_id="r0_k0_v3")
    op.rank = 0
    op.aiv_idx = 3
    op.params = {"size": 1024, "pe": 1}

    mapped = map_operation(op, seq=0)
    assert mapped["lane_id"] == "r0.aiv3.mte2"
    assert mapped["engine"] == "MTE2"
    assert mapped["size"] == 1024
```

**Step 2: Run test to verify it fails**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_op_mapper.py::test_map_copy_op_to_mte_lane -v`
Expected: FAIL with import error or missing function.

**Step 3: Write minimal implementation**

```python
ENGINE_MAP = {
    "OP_COPY_GM2UB": "MTE2",
    "OP_COPY_UB2GM": "MTE3",
    "OP_SET_FLAG": "EVENT",
    "OP_WAIT_FLAG": "EVENT",
    "OP_GM_LOAD": "SCALAR",
    "OP_GM_STORE": "SCALAR",
    "OP_CACHE_LINE_INVALIDATE": "SCALAR",
    "OP_PIPE_BARRIER": "PIPE",
    "OP_CACHE_FLUSH": "PIPE",
    "OP_RDMA_POST_SEND": "RDMA",
    "OP_RDMA_POLL_CQ": "RDMA",
    "OP_SDMA_POST_SEND": "SDMA",
}


def map_operation(op, seq: int) -> dict:
    engine = ENGINE_MAP.get(op.op_type, "OTHER")
    lane_id = f"r{op.rank}.aiv{op.aiv_idx}.{engine.lower()}"
    return {
        "event_id": f"ev{seq}",
        "lane_id": lane_id,
        "engine": engine,
        "op_type": op.op_type,
        "rank": op.rank,
        "aiv_idx": op.aiv_idx,
        "kernel_id": op.kernel_id,
        "size": int(op.params.get("size", 0) or 0),
        "params": dict(op.params),
        "op_id": op.op_id,
        "parent_op_id": op.parent_op_id,
    }
```

**Step 4: Run test to verify it passes**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_op_mapper.py -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add tests/unit/test_simulator_op_mapper.py netidsl/simulator/op_mapper.py
git commit -m "feat: add operation mapper for simulator lanes"
```

### Task 3: Add configurable timing model (latency + size/bandwidth)

**Files:**
- Create: `netidsl/simulator/defaults.py`
- Create: `netidsl/simulator/timing.py`
- Test: `tests/unit/test_simulator_timing.py`

**Step 1: Write the failing test**

```python
from netidsl.simulator.timing import estimate_duration_ns


def test_copy_duration_scales_with_size():
    small = estimate_duration_ns("MTE2", "OP_COPY_GM2UB", size=1024)
    large = estimate_duration_ns("MTE2", "OP_COPY_GM2UB", size=1024 * 1024)
    assert large > small
    assert small > 0
```

**Step 2: Run test to verify it fails**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_timing.py::test_copy_duration_scales_with_size -v`
Expected: FAIL with missing module/function.

**Step 3: Write minimal implementation**

```python
# defaults.py
LATENCY_NS = {"MTE2": 120, "MTE3": 120, "EVENT": 40, "SCALAR": 80, "PIPE": 60, "RDMA": 300, "SDMA": 180, "OTHER": 100}
BW_BYTES_PER_NS = {"MTE2": 64.0, "MTE3": 64.0, "RDMA": 32.0, "SDMA": 48.0, "SCALAR": 8.0, "EVENT": 1.0, "PIPE": 1.0, "OTHER": 8.0}

# timing.py
def estimate_duration_ns(engine: str, op_type: str, size: int = 0) -> int:
    from .defaults import LATENCY_NS, BW_BYTES_PER_NS
    base = LATENCY_NS.get(engine, LATENCY_NS["OTHER"])
    bw = BW_BYTES_PER_NS.get(engine, BW_BYTES_PER_NS["OTHER"])
    transfer = int(max(0, size) / bw) if size else 0
    return max(1, base + transfer)
```

**Step 4: Run test to verify it passes**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_timing.py -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add tests/unit/test_simulator_timing.py netidsl/simulator/defaults.py netidsl/simulator/timing.py
git commit -m "feat: add configurable timing estimation model"
```

### Task 4: Implement dependency-aware lane scheduler

**Files:**
- Create: `netidsl/simulator/scheduler.py`
- Test: `tests/unit/test_simulator_scheduler.py`

**Step 1: Write the failing test**

```python
from netidsl.simulator.scheduler import schedule_events


def test_same_lane_events_do_not_overlap():
    mapped = [
        {"event_id": "e0", "lane_id": "r0.aiv0.mte2", "engine": "MTE2", "op_type": "OP_COPY_GM2UB", "size": 1024, "deps": []},
        {"event_id": "e1", "lane_id": "r0.aiv0.mte2", "engine": "MTE2", "op_type": "OP_COPY_GM2UB", "size": 1024, "deps": ["e0"]},
    ]
    out = schedule_events(mapped)
    assert out[1]["start_ns"] >= out[0]["end_ns"]
```

**Step 2: Run test to verify it fails**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_scheduler.py::test_same_lane_events_do_not_overlap -v`
Expected: FAIL with missing module/function.

**Step 3: Write minimal implementation**

```python
from .timing import estimate_duration_ns


def schedule_events(mapped_events: list[dict]) -> list[dict]:
    lane_next: dict[str, int] = {}
    end_by_event: dict[str, int] = {}
    scheduled: list[dict] = []

    for ev in mapped_events:
        deps = ev.get("deps", [])
        dep_ready = max([end_by_event.get(d, 0) for d in deps], default=0)
        lane_ready = lane_next.get(ev["lane_id"], 0)
        start = max(dep_ready, lane_ready)
        dur = estimate_duration_ns(ev["engine"], ev["op_type"], size=int(ev.get("size", 0)))
        end = start + dur
        lane_next[ev["lane_id"]] = end
        end_by_event[ev["event_id"]] = end
        scheduled.append({**ev, "start_ns": start, "end_ns": end, "duration_ns": dur})

    return scheduled
```

**Step 4: Run test to verify it passes**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_scheduler.py -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add tests/unit/test_simulator_scheduler.py netidsl/simulator/scheduler.py
git commit -m "feat: add dependency-aware simulator scheduler"
```

### Task 5: Integrate PB parsing, mapping, scheduling, and swimlane JSON rendering

**Files:**
- Create: `netidsl/simulator/swimlane_json.py`
- Modify: `netidsl/simulator/pipeline.py`
- Modify: `netidsl/simulator/op_mapper.py`
- Test: `tests/unit/test_simulator_pipeline_pb.py`

**Step 1: Write the failing test**

```python
from netidsl.simulator.pipeline import simulate_pb_to_swimlane


def test_allgather_pb_can_generate_swimlane_json():
    data = simulate_pb_to_swimlane("examples/collective/allgather/allgather.pb")
    assert data["lanes"]
    assert data["events"]
    assert data["summary"]["total_time_ns"] > 0
    assert all(e["end_ns"] >= e["start_ns"] for e in data["events"])
```

**Step 2: Run test to verify it fails**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_pipeline_pb.py::test_allgather_pb_can_generate_swimlane_json -v`
Expected: FAIL because pipeline still returns empty lanes/events.

**Step 3: Write minimal implementation**

```python
# pipeline.py
from netidsl.codegen.pb_serializer import deserialize_trace
from .op_mapper import map_operation, infer_dependencies
from .scheduler import schedule_events
from .swimlane_json import build_swimlane_payload


def simulate_pb_to_swimlane(pb_path: str) -> dict:
    ops, _cfg = deserialize_trace(pb_path)
    mapped = [map_operation(op, seq=i) for i, op in enumerate(ops) if op.level == "hardware"]
    mapped = infer_dependencies(mapped)
    scheduled = schedule_events(mapped)
    return build_swimlane_payload(pb_path, scheduled)
```

**Step 4: Run test to verify it passes**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_pipeline_pb.py -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add tests/unit/test_simulator_pipeline_pb.py netidsl/simulator/swimlane_json.py netidsl/simulator/pipeline.py netidsl/simulator/op_mapper.py
git commit -m "feat: add pb-to-swimlane simulation pipeline"
```

### Task 6: Add CLI entry for pb -> swimlane json conversion

**Files:**
- Create: `tools/pb_swimlane_sim.py`
- Test: `tests/unit/test_simulator_cli.py`

**Step 1: Write the failing test**

```python
import json
import subprocess
from pathlib import Path


def test_cli_generates_output_json(tmp_path: Path):
    out = tmp_path / "allgather_swimlane.json"
    cmd = [
        "python", "tools/pb_swimlane_sim.py",
        "--input", "examples/collective/allgather/allgather.pb",
        "--output", str(out),
    ]
    subprocess.run(cmd, check=True)
    data = json.loads(out.read_text())
    assert "lanes" in data and "events" in data
```

**Step 2: Run test to verify it fails**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_cli.py::test_cli_generates_output_json -v`
Expected: FAIL because CLI file does not exist.

**Step 3: Write minimal implementation**

```python
# tools/pb_swimlane_sim.py
import argparse
import json
from pathlib import Path
from netidsl.simulator.pipeline import simulate_pb_to_swimlane


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    data = simulate_pb_to_swimlane(args.input)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
```

**Step 4: Run test to verify it passes**

Run: `source .venv/bin/activate && pytest tests/unit/test_simulator_cli.py -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add tests/unit/test_simulator_cli.py tools/pb_swimlane_sim.py
git commit -m "feat: add pb swimlane simulation cli"
```

### Task 7: Add user-facing docs and usage examples

**Files:**
- Modify: `docs/guides/TRACE_REPL_GUIDE.md`
- Modify: `README.md`

**Step 1: Write docs-focused failing check (command-level)**

```bash
rg -n "pb_swimlane_sim.py|swimlane" README.md docs/guides/TRACE_REPL_GUIDE.md
```

Expected: no simulator usage section yet.

**Step 2: Verify docs check fails**

Run: `rg -n "pb_swimlane_sim.py|swimlane" README.md docs/guides/TRACE_REPL_GUIDE.md`
Expected: non-zero exit code or missing key usage lines.

**Step 3: Write minimal docs update**

```markdown
# README.md (append section)
python tools/pb_swimlane_sim.py \
  --input examples/collective/allgather/allgather.pb \
  --output outputs/allgather_swimlane.json
```

Include:
- output JSON schema summary (`meta/lanes/events/summary`)
- assumptions of timing model (`latency + size/bandwidth`)
- current supported op subset for MVP.

**Step 4: Run docs check to verify it passes**

Run: `rg -n "pb_swimlane_sim.py|swimlane" README.md docs/guides/TRACE_REPL_GUIDE.md`
Expected: hits in both files.

**Step 5: Commit**

```bash
git add README.md docs/guides/TRACE_REPL_GUIDE.md
git commit -m "docs: add pb swimlane simulator usage and assumptions"
```

### Task 8: End-to-end verification and baseline output generation

**Files:**
- Generate: `outputs/allgather_swimlane.json` (local artifact, do not commit unless explicitly requested)
- Modify: none required

**Step 1: Run full simulator-related test suite**

```bash
source .venv/bin/activate && pytest \
  tests/unit/test_simulator_contract.py \
  tests/unit/test_simulator_op_mapper.py \
  tests/unit/test_simulator_timing.py \
  tests/unit/test_simulator_scheduler.py \
  tests/unit/test_simulator_pipeline_pb.py \
  tests/unit/test_simulator_cli.py -q
```

**Step 2: Verify all tests pass**

Expected: all PASS.

**Step 3: Generate real allgather swimlane JSON**

```bash
source .venv/bin/activate && python tools/pb_swimlane_sim.py \
  --input examples/collective/allgather/allgather.pb \
  --output outputs/allgather_swimlane.json
```

**Step 4: Validate output JSON shape and key metrics**

```bash
source .venv/bin/activate && python - <<'PY'
import json
from pathlib import Path
p = Path("outputs/allgather_swimlane.json")
d = json.loads(p.read_text())
assert d["lanes"] and d["events"]
assert d["summary"]["total_time_ns"] >= max(e["end_ns"] for e in d["events"])
print("ok", len(d["lanes"]), len(d["events"]), d["summary"]["total_time_ns"])
PY
```

**Step 5: Commit**

```bash
git add netidsl/simulator tests/unit tools/pb_swimlane_sim.py README.md docs/guides/TRACE_REPL_GUIDE.md
git commit -m "feat: implement pb-driven npu swimlane simulator"
```

