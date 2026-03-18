from pathlib import Path
import importlib.util

from netidsl.simulator.op_mapper import infer_dependencies, map_operation


def _load_example_module():
    mod_path = Path("examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.py")
    spec = importlib.util.spec_from_file_location("dispatch_combine_shmem_example", mod_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_dispatch_combine_shmem_trace_contract():
    module = _load_example_module()
    ops = module.run_dispatch_combine_shmem(nranks=2, aiv_num=4, m=16, k=32, topk=2, expert_per_rank=2)

    phases = {
        op.params.get("phase")
        for op in ops
        if op.level == "primitive" and op.params.get("phase")
    }
    assert {"dispatch", "gmm1", "gmm2", "combine", "cross_rank_sync"}.issubset(phases)

    assert any(op.op_type == "OP_CROSS_CORE_SET_FLAG" for op in ops)
    assert any(op.op_type == "OP_CROSS_CORE_WAIT_FLAG" for op in ops)
    assert any(op.op_type == "OP_CROSS_RANK_SYNC" for op in ops)
    assert any(op.op_type == "OP_GM_STORE" for op in ops)
    assert any(op.op_type == "OP_CACHE_LINE_INVALIDATE" for op in ops)

    transfer_ops = [op for op in ops if "logical_bytes" in op.params and "actual_bytes" in op.params]
    assert transfer_ops, "expected transfer ops with logical_bytes/actual_bytes"
    assert any(op.params["actual_bytes"] < op.params["logical_bytes"] for op in transfer_ops)
    assert not any(op.op_type == "OP_SEGMENTED_PEER_COPY_PH" for op in ops)
    assert any(op.op_type == "OP_COMPUTE_STAGE_PH" for op in ops)
    assert not any(op.op_type.startswith("OP_RESOURCE_CLAIM_") for op in ops)

    wait_checks = [op for op in ops if op.op_type == "OP_SIGNAL_WAIT_CHECK"]
    assert wait_checks, "expected signal wait checks"
    assert any(
        "assume_satisfied" in op.params
        and "assume_value" in op.params
        and "assume_spins" in op.params
        for op in wait_checks
    )

    compute_ops = [op for op in ops if op.op_type == "OP_COMPUTE_STAGE"]
    assert compute_ops, "expected OP_COMPUTE_STAGE events"
    assert {"AIC", "AIV"}.issubset({op.params.get("unit") for op in compute_ops})
    resources = set()
    claims = []
    for op in compute_ops:
        for claim in op.params.get("resource_claims", []):
            resources.add(claim.get("resource"))
            claims.append(claim)
    assert {"MTE1", "MTE2", "MTE3", "PIPE_FIX"}.issubset(resources)
    assert claims, "expected non-empty resource claims"
    for claim in claims:
        assert "direction" in claim
        assert "bytes" in claim
        assert "scope" in claim

    move_hw_ops = [op for op in ops if op.level == "hardware" and op.op_type in {
        "OP_COPY_GM2L1",
        "OP_COPY_L12L0",
        "OP_COPY_GM2UB",
        "OP_COPY_UB2GM",
        "OP_FIXPIPE_L0C2GM",
    }]
    assert move_hw_ops, "expected concrete movement hardware ops"


def test_dispatch_combine_shmem_gmm_has_explicit_hard_event_sync():
    module = _load_example_module()
    ops = module.run_dispatch_combine_shmem(nranks=2, aiv_num=4, m=16, k=32, topk=2, expert_per_rank=2)

    hard_events = [
        op for op in ops
        if op.level == "hardware"
        and op.op_type in {"OP_SET_FLAG", "OP_WAIT_FLAG"}
        and op.params.get("phase") in {"gmm1", "gmm2"}
    ]
    assert hard_events, "expected explicit hard-event sync in gmm phases"

    event_types = {op.params.get("event_type") for op in hard_events}
    assert {"MTE1_MTE2", "MTE2_MTE1", "V_MTE2", "MTE2_V", "MTE3_V", "V_MTE3"}.issubset(event_types)


def test_dispatch_combine_shmem_gmm_waits_are_token_paired():
    module = _load_example_module()
    ops = module.run_dispatch_combine_shmem(nranks=2, aiv_num=4, m=16, k=32, topk=2, expert_per_rank=2)

    mapped = [
        map_operation(op, seq=idx)
        for idx, op in enumerate(ops)
        if op.level == "hardware"
    ]
    infer_dependencies(mapped)
    event_by_id = {ev["event_id"]: ev for ev in mapped}

    required_keys = {("MTE1_MTE2", 0), ("MTE1_MTE2", 1), ("FIX_MTE2", 0), ("M_MTE1", 0), ("M_MTE1", 1)}
    seen_wait_keys = set()

    for ev in mapped:
        if ev["op_type"] != "OP_WAIT_FLAG":
            continue
        params = ev.get("params", {}) or {}
        if params.get("phase") != "gmm1":
            continue
        key = (params.get("event_type"), params.get("event_id"))
        if key not in required_keys:
            continue
        seen_wait_keys.add(key)
        dep_events = [event_by_id[d] for d in ev.get("deps", []) if d in event_by_id]
        assert any(
            dep["op_type"] == "OP_SET_FLAG"
            and (dep.get("params", {}) or {}).get("event_type") == key[0]
            and (dep.get("params", {}) or {}).get("event_id") == key[1]
            for dep in dep_events
        ), f"wait {ev['event_id']} missing paired set dependency for {key}"

    assert required_keys.issubset(seen_wait_keys)


def test_dispatch_combine_shmem_hard_events_not_misattributed_to_dispatch_or_combine():
    module = _load_example_module()
    ops = module.run_dispatch_combine_shmem(nranks=2, aiv_num=4, m=16, k=32, topk=2, expert_per_rank=2)

    primitive_by_id = {op.op_id: op for op in ops if op.level == "primitive" and op.op_id}
    hard_events = [
        op for op in ops
        if op.level == "hardware"
        and op.op_type in {"OP_SET_FLAG", "OP_WAIT_FLAG"}
        and op.params.get("phase") in {"gmm1", "gmm2"}
    ]
    assert hard_events, "expected explicit hard-event sync in gmm phases"

    for op in hard_events:
        parent = primitive_by_id.get(op.parent_op_id)
        if parent is None:
            continue
        assert parent.params.get("stage_id") not in {"dispatch", "combine"}, (
            f"hard event {op.op_id} in phase={op.params.get('phase')} "
            f"misattributed to parent stage={parent.params.get('stage_id')}"
        )
