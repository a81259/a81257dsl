"""Map operations to simulation-ready event records."""

import ast
from typing import Dict, List, Optional, Tuple

from netidsl.core.operation import Operation
from netidsl.simulator.sync_keys import cross_core_key, hard_event_key, signal_address_key


ENGINE_MAP: Dict[str, str] = {
    "OP_COPY_GM2L1": "MTE2",
    "OP_COPY_L12L0": "MTE1",
    "OP_COPY_L02L1": "MTE1",
    "OP_COPY_GM2UB": "MTE2",
    "OP_COPY_UB2GM": "MTE3",
    "OP_FIXPIPE_L0C2GM": "PIPE_FIX",
    "OP_ASCENDC_SYNCALL": "PIPE",
    "OP_SET_FLAG": "EVENT",
    "OP_WAIT_FLAG": "EVENT",
    "OP_ASCENDC_CROSS_CORE_SET_FLAG": "EVENT",
    "OP_ASCENDC_CROSS_CORE_WAIT_FLAG": "EVENT",
    "OP_BARRIER_NOTIFY": "EVENT",
    "OP_BARRIER_WAIT": "EVENT",
    "OP_SIGNAL_WAIT_CHECK": "EVENT",
    "OP_GM_LOAD": "SCALAR",
    "OP_GM_STORE": "SCALAR",
    "OP_CACHE_LINE_INVALIDATE": "SCALAR",
    "OP_PIPE_BARRIER": "PIPE",
    "OP_CACHE_FLUSH": "PIPE",
    "OP_RDMA_POST_SEND": "RDMA",
    "OP_RDMA_BUILD_WQE": "RDMA",
    "OP_RDMA_WRITE_HEAD": "RDMA",
    "OP_RDMA_RING_DOORBELL": "RDMA",
    "OP_RDMA_POLL_CQ": "RDMA",
    "OP_SDMA_POST_SEND": "SDMA",
    "OP_SDMA_PREPARE_SQE": "SDMA",
    "OP_SDMA_RING_DOORBELL": "SDMA",
    "OP_SDMA_POLL_CQ": "SDMA",
    "OP_CROSS_RANK_SYNC": "EVENT",
}

PIPE_MAP: Dict[str, str] = {
    str(k).upper(): str(v)
    for k, v in {
        "MTE1": "MTE1",
        "MTE2": "MTE2",
        "MTE3": "MTE3",
        "V": "AIV",
        "M": "AIC",
        "S": "SCALAR",
        "FIX": "PIPE_FIX",
        "RDMA": "RDMA",
        "SDMA": "SDMA",
    }.items()
}

PIPE_ALIAS_MAP: Dict[str, str] = {
    str(k).upper(): str(v).upper()
    for k, v in {
        "PIPE_ALL": "ALL",
        "ALL": "ALL",
        "PIPE_MTE1": "MTE1",
        "MTE1": "MTE1",
        "PIPE_MTE2": "MTE2",
        "MTE2": "MTE2",
        "PIPE_MTE3": "MTE3",
        "MTE3": "MTE3",
        "PIPE_V": "V",
        "V": "V",
        "AIV": "V",
        "PIPE_M": "M",
        "M": "M",
        "AIC": "M",
        "CUBE": "M",
        "PIPE_S": "S",
        "S": "S",
        "SCALAR": "S",
        "PIPE_FIX": "FIX",
        "FIX": "FIX",
        "FIXPIPE": "FIX",
        "PIPE_RDMA": "RDMA",
        "RDMA": "RDMA",
        "PIPE_SDMA": "SDMA",
        "SDMA": "SDMA",
        "PIPE": "PIPE",
    }.items()
}

PLACEHOLDER_PRIORITY: Tuple[str, ...] = (
    "MTE1",
    "MTE2",
    "MTE3",
    "PIPE_FIX",
    "PIPE_V",
    "PIPE",
)

SYNC_LIKE_OPS_SET = {
    "OP_SET_FLAG",
    "OP_WAIT_FLAG",
    "OP_ASCENDC_SYNCALL",
    "OP_PIPE_BARRIER",
    "OP_BARRIER_NOTIFY",
    "OP_BARRIER_WAIT",
    "OP_ASCENDC_CROSS_CORE_SET_FLAG",
    "OP_ASCENDC_CROSS_CORE_WAIT_FLAG",
    "OP_SIGNAL_WAIT_CHECK",
}

CONTROL_GATE_OPS_SET = {
    "OP_ASCENDC_CROSS_CORE_WAIT_FLAG",
    "OP_ASCENDC_SYNCALL",
    "OP_PIPE_BARRIER",
    "OP_BARRIER_WAIT",
    "OP_SIGNAL_WAIT_CHECK",
}

DEFAULT_PIPE_CFG: Dict[str, str] = {
    "op_pipe_barrier": "PIPE_ALL",
    "cross_core_set_flag": "PIPE_S",
    "cross_core_wait_flag": "S",
}


def _normalize_engine_name(v: object) -> str:
    s = str(v or "").strip().upper()
    return s if s else "OTHER"


def _decode_struct_param(v: object) -> object:
    if isinstance(v, str):
        s = v.strip()
        if (
            (s.startswith("{") and s.endswith("}"))
            or (s.startswith("[") and s.endswith("]"))
            or (s.startswith("(") and s.endswith(")"))
        ):
            try:
                return _decode_struct_param(ast.literal_eval(s))
            except (ValueError, SyntaxError):
                return v
        return v
    if isinstance(v, dict):
        return {k: _decode_struct_param(val) for k, val in v.items()}
    if isinstance(v, list):
        return [_decode_struct_param(item) for item in v]
    if isinstance(v, tuple):
        return tuple(_decode_struct_param(item) for item in v)
    return v


def _sum_claim_bytes(resource_claims: object) -> Optional[int]:
    if not isinstance(resource_claims, list):
        return None
    total = 0
    found = False
    for claim in resource_claims:
        if not isinstance(claim, dict):
            continue
        b = _as_int(claim.get("bytes"))
        if b is None:
            continue
        total += max(0, b)
        found = True
    return total if found else None


def _pick_event_size(params: Dict) -> int:
    for key in ("size", "actual_bytes", "logical_bytes", "scale_bytes"):
        v = _as_int(params.get(key))
        if v is not None and v > 0:
            return v
    metrics = params.get("metrics")
    if isinstance(metrics, dict):
        for key in ("actual_bytes", "logical_bytes", "scale_bytes"):
            v = _as_int(metrics.get(key))
            if v is not None and v > 0:
                return v
    claim_total = _sum_claim_bytes(params.get("resource_claims"))
    if claim_total is not None and claim_total > 0:
        return claim_total
    return 0


def _infer_placeholder_engine(op_type: str, params: Dict, parent_op_type: str) -> str:
    primitive_type = str(params.get("primitive_op_type") or parent_op_type or "")
    if primitive_type == "OP_SEGMENTED_PEER_COPY":
        semantic_engine = _normalize_engine_name(params.get("engine"))
        direction = str(params.get("direction", "")).lower()
        if semantic_engine == "MTE":
            if direction == "get":
                return "MTE2"
            if direction == "put":
                return "MTE3"
        if semantic_engine != "OTHER":
            return semantic_engine

    if primitive_type == "OP_COMPUTE_STAGE":
        unit = _normalize_engine_name(params.get("unit"))
        if unit in {"AIC", "AIV"}:
            return unit
        claims = params.get("resource_claims")
        if isinstance(claims, list):
            resources = [
                _normalize_engine_name(claim.get("resource"))
                for claim in claims
                if isinstance(claim, dict)
            ]
            for preferred in PLACEHOLDER_PRIORITY:
                if preferred in resources:
                    return preferred
            if resources:
                return resources[0]

    semantic_engine = _normalize_engine_name(params.get("engine"))
    if semantic_engine != "OTHER":
        return semantic_engine

    primitive_engine = _normalize_engine_name(ENGINE_MAP.get(primitive_type, "OTHER"))
    if primitive_engine != "OTHER":
        return primitive_engine

    return _normalize_engine_name(ENGINE_MAP.get(op_type, "OTHER"))


def _resolve_engine(op_type: str, params: Dict, parent_op_type: str) -> str:
    if op_type in {"OP_SET_FLAG", "OP_WAIT_FLAG"}:
        event_type = str(params.get("event_type", "")).strip().upper()
        if "_" in event_type:
            src_tok, dst_tok = event_type.split("_", 1)
            src_engine = PIPE_MAP.get(src_tok, "")
            dst_engine = PIPE_MAP.get(dst_tok, "")
            if op_type == "OP_SET_FLAG" and src_engine:
                return src_engine
            if op_type == "OP_WAIT_FLAG" and dst_engine:
                return dst_engine

    mapped = ENGINE_MAP.get(op_type)
    if mapped:
        return mapped
    if op_type.endswith("_PH"):
        return _infer_placeholder_engine(op_type, params, parent_op_type)
    semantic_engine = _normalize_engine_name(params.get("engine"))
    if semantic_engine != "OTHER":
        return semantic_engine
    return "OTHER"


def _as_int(v: object) -> Optional[int]:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        try:
            return int(v, 0)
        except ValueError:
            return None
    return None


def _event_seq(event_id: object) -> int:
    s = str(event_id)
    if s.startswith("ev"):
        try:
            return int(s[2:])
        except ValueError:
            return 0
    try:
        return int(s)
    except ValueError:
        return 0


def _compare(lhs: int, op: str, rhs: int) -> bool:
    c = str(op or "EQ").upper()
    if c == "EQ":
        return lhs == rhs
    if c == "NE":
        return lhs != rhs
    if c == "LT":
        return lhs < rhs
    if c == "LE":
        return lhs <= rhs
    if c == "GT":
        return lhs > rhs
    if c == "GE":
        return lhs >= rhs
    return False


def _sync_scope_key(ev: Dict) -> Optional[Tuple]:
    """Return sync scope key for barrier/fence-style events."""
    op_type = str(ev.get("op_type"))
    params = ev.get("params", {}) or {}

    if op_type in {"OP_ASCENDC_SYNCALL"}:
        return (
            op_type,
            str(params.get("sync_group", "rank_all_aiv")),
        )
    if op_type in {"OP_BARRIER_NOTIFY", "OP_BARRIER_WAIT"}:
        return (
            op_type,
            str(params.get("team", "WORLD")),
            bool(params.get("vec", False)),
        )
    if op_type in {"OP_WAIT_FLAG"}:
        return (
            op_type,
            int(ev.get("aiv_idx", -1)),
            _as_int(params.get("event_id")),
            str(params.get("event_type", "")),
        )
    if op_type in {"OP_ASCENDC_CROSS_CORE_WAIT_FLAG"}:
        return (
            op_type,
            _as_int(params.get("channel")),
            _as_int(params.get("value")),
        )
    return None


def _normalize_pipe_name(pipe: object) -> str:
    p = str(pipe or "").strip().upper()
    normalized = PIPE_ALIAS_MAP.get(p, p)
    return normalized if normalized else "UNKNOWN"


def _event_pipe_name(ev: Dict) -> str:
    op_type = str(ev.get("op_type", ""))
    params = ev.get("params", {}) or {}
    if op_type == "OP_PIPE_BARRIER":
        return _normalize_pipe_name(params.get("pipe", DEFAULT_PIPE_CFG["op_pipe_barrier"]))
    if op_type == "OP_ASCENDC_CROSS_CORE_SET_FLAG":
        # CrossCoreSetFlag 模板参数携带 pipe 信息。
        return _normalize_pipe_name(params.get("pipe", DEFAULT_PIPE_CFG["cross_core_set_flag"]))
    if op_type == "OP_ASCENDC_CROSS_CORE_WAIT_FLAG":
        # 手册语义: CrossCoreWaitFlag 默认在 PIPE_S 上执行。
        return _normalize_pipe_name(DEFAULT_PIPE_CFG["cross_core_wait_flag"])

    engine = _normalize_engine_name(ev.get("engine"))
    if engine == "MTE1":
        return "MTE1"
    if engine == "MTE2":
        return "MTE2"
    if engine == "MTE3":
        return "MTE3"
    if engine == "AIV":
        return "V"
    if engine == "AIC":
        return "M"
    if engine == "SCALAR":
        return "S"
    if engine == "PIPE_FIX":
        return "FIX"
    if engine == "RDMA":
        return "RDMA"
    if engine == "SDMA":
        return "SDMA"
    if engine == "PIPE":
        return "PIPE"
    return "UNKNOWN"


def map_operation(
    op: Operation,
    seq: int,
    op_type_by_id: Optional[Dict[str, str]] = None,
    op_by_id: Optional[Dict[str, Operation]] = None,
) -> Dict:
    """Map an operation into a normalized event dictionary."""
    rank = op.rank if op.rank is not None else -1
    aiv_idx = op.aiv_idx if op.aiv_idx is not None else -1
    params = {
        k: _decode_struct_param(v)
        for k, v in dict(op.params).items()
    }
    parent_op_id = op.parent_op_id
    parent_op_type = ""
    if op_type_by_id and parent_op_id:
        parent_op_type = op_type_by_id.get(parent_op_id, "")
    parent_primitive: Optional[Operation] = None
    if op_by_id and parent_op_id:
        parent_primitive = op_by_id.get(parent_op_id)

    # For placeholder hardware events, surface parent primitive params so the
    # swimlane payload can still expose semantic fields in UI.
    if op.op_type.endswith("_PH") and parent_primitive is not None:
        primitive_params = {
            k: _decode_struct_param(v)
            for k, v in dict(parent_primitive.params).items()
        }
        params.setdefault("primitive_params", primitive_params)
        for k, v in primitive_params.items():
            params.setdefault(k, v)
    engine = _resolve_engine(op.op_type, params, parent_op_type)
    lane_id = "r{0}.aiv{1}.{2}".format(rank, aiv_idx, engine.lower())
    size = _pick_event_size(params)

    remote_pe = params.get("pe", params.get("target_pe", None))
    if remote_pe is not None:
        parsed_remote_pe = _as_int(remote_pe)
        if parsed_remote_pe is not None:
            remote_pe = parsed_remote_pe

    raw_deps = params.get("deps", [])
    explicit_deps: List[str] = []
    if isinstance(raw_deps, (list, tuple)):
        explicit_deps = [str(dep) for dep in raw_deps if dep is not None]
    elif raw_deps is not None:
        explicit_deps = [str(raw_deps)]
    raw_runtime_deps = params.get("runtime_deps", [])
    runtime_deps: List[str] = []
    if isinstance(raw_runtime_deps, (list, tuple)):
        runtime_deps = [str(dep) for dep in raw_runtime_deps if dep is not None]
    elif raw_runtime_deps is not None:
        runtime_deps = [str(raw_runtime_deps)]

    return {
        "event_id": "ev{0}".format(seq),
        "lane_id": lane_id,
        "engine": engine,
        "op_type": op.op_type,
        "rank": rank,
        "aiv_idx": aiv_idx,
        "kernel_id": op.kernel_id,
        "size": size,
        "params": params,
        "op_id": op.op_id,
        "parent_op_id": parent_op_id,
        "parent_op_type": parent_op_type,
        "primitive_op_id": parent_op_id,
        "primitive_op_type": parent_op_type,
        "remote_pe": remote_pe,
        "deps": explicit_deps,
        "runtime_deps": runtime_deps,
    }


def infer_dependencies(events: List[Dict]) -> List[Dict]:
    """Infer synchronization-aware dependencies among mapped events."""
    last_in_aiv: Dict[Tuple[int, int], str] = {}
    last_pipe_event_by_aiv: Dict[Tuple[int, int], Dict[str, str]] = {}
    hard_set_events_by_key: Dict[Tuple, List[str]] = {}
    hard_wait_events_by_key: Dict[Tuple, List[str]] = {}
    cross_core_set_events_by_key: Dict[Tuple, List[str]] = {}
    cross_core_wait_events_by_key: Dict[Tuple, List[str]] = {}
    barrier_notify_by_occurrence: Dict[Tuple[str, bool, int], List[str]] = {}
    barrier_wait_by_occurrence: Dict[Tuple[str, bool, int], List[str]] = {}
    # Need global visibility for wait->store dependency because the producer
    # store can appear later in trace order (e.g., cross-rank allgather).
    stores_by_signal_key: Dict[Tuple, List[Dict]] = {}
    rdma_posts: Dict[Tuple[int, int, int], List[str]] = {}
    rdma_ring_by_queue: Dict[Tuple[int, int, int], str] = {}
    sdma_ring_by_queue: Dict[Tuple[int, int], str] = {}

    # Barrier/fence groups: same rank + sync key + local occurrence index per AIV.
    sync_occurrence: Dict[Tuple[int, int, Tuple], int] = {}
    sync_groups: Dict[Tuple[int, Tuple, int], List[str]] = {}
    pre_aiv_by_event: Dict[str, Optional[str]] = {}
    control_gate_by_aiv: Dict[Tuple[int, int], str] = {}
    # 每条 lane 仅在 gate 切换后的首次事件挂载 gate 依赖。
    gate_attached_by_lane: Dict[Tuple[int, int, str], str] = {}
    # 同一 rank/aiv/pipe 指令流必须保持顺序。
    last_event_by_lane: Dict[Tuple[int, int, str], str] = {}

    event_by_id: Dict[str, Dict] = {}
    valid_event_ids = {str(ev.get("event_id")) for ev in events}
    event_id_by_op_id: Dict[str, str] = {}
    for ev in events:
        op_id = ev.get("op_id")
        if op_id:
            event_id_by_op_id[str(op_id)] = str(ev.get("event_id"))

    for ev in events:
        if ev.get("op_type") != "OP_GM_STORE":
            continue
        params = ev.get("params", {}) or {}
        sig_key = signal_address_key(params)
        if sig_key is None:
            continue
        stores_by_signal_key.setdefault(sig_key, []).append(ev)
    for store_list in stores_by_signal_key.values():
        store_list.sort(key=lambda x: _event_seq(x.get("event_id")))

    for ev in events:
        event_id = str(ev.get("event_id"))
        event_by_id[event_id] = ev
        raw_deps = ev.get("deps", []) or []
        deps = set()
        for dep in raw_deps:
            dep_s = str(dep)
            if dep_s in valid_event_ids:
                deps.add(dep_s)
                continue
            mapped_dep = event_id_by_op_id.get(dep_s)
            if mapped_dep:
                deps.add(mapped_dep)
        raw_runtime_deps = ev.get("runtime_deps", []) or []
        runtime_deps = set()
        for dep in raw_runtime_deps:
            dep_s = str(dep)
            if dep_s in valid_event_ids:
                runtime_deps.add(dep_s)
                continue
            mapped_dep = event_id_by_op_id.get(dep_s)
            if mapped_dep:
                runtime_deps.add(mapped_dep)

        rank = int(ev.get("rank", -1))
        aiv_idx = int(ev.get("aiv_idx", -1))
        op_type = ev.get("op_type")
        params = ev.get("params", {})
        sync_mode = str(params.get("sync_mode", "")).lower()
        explicit_sync_mode = sync_mode == "explicit"
        is_sync_like = op_type in SYNC_LIKE_OPS_SET
        aiv_key = (rank, aiv_idx)
        lane_pipe = _event_pipe_name(ev)
        lane_key = (rank, aiv_idx, lane_pipe)

        prev_lane = None
        if rank >= 0 and aiv_idx >= 0:
            prev_lane = last_event_by_lane.get(lane_key)
        if prev_lane and prev_lane != event_id:
            deps.add(prev_lane)

        pre_aiv = None
        if is_sync_like and not explicit_sync_mode:
            pre_aiv = last_in_aiv.get(aiv_key)
        pre_aiv_by_event[event_id] = pre_aiv
        if pre_aiv:
            deps.add(pre_aiv)
        # Sync-wait/barrier 作为 control gate:
        # gate 之后每条资源 lane 的首个事件需要等待 gate 完成一次。
        gate_dep = control_gate_by_aiv.get(aiv_key)
        if gate_dep and gate_dep != event_id:
            lane_gate_key = (rank, aiv_idx, lane_pipe)
            if gate_attached_by_lane.get(lane_gate_key) != gate_dep:
                deps.add(gate_dep)
                gate_attached_by_lane[lane_gate_key] = gate_dep

        if op_type == "OP_SET_FLAG":
            key = hard_event_key(
                rank=rank,
                core=aiv_idx,
                event_type=str(params.get("event_type", "")),
                event_id=int(params.get("event_id", -1)),
            )
            hard_set_events_by_key.setdefault(key, []).append(event_id)
        elif op_type == "OP_WAIT_FLAG":
            key = hard_event_key(
                rank=rank,
                core=aiv_idx,
                event_type=str(params.get("event_type", "")),
                event_id=int(params.get("event_id", -1)),
            )
            hard_wait_events_by_key.setdefault(key, []).append(event_id)

        if op_type == "OP_ASCENDC_CROSS_CORE_SET_FLAG":
            key = cross_core_key(
                rank=rank,
                channel=int(params.get("channel", -1)),
                value=int(params.get("value", -1)),
            )
            cross_core_set_events_by_key.setdefault(key, []).append(event_id)
        elif op_type == "OP_ASCENDC_CROSS_CORE_WAIT_FLAG":
            key = cross_core_key(
                rank=rank,
                channel=int(params.get("channel", -1)),
                value=int(params.get("value", -1)),
            )
            cross_core_wait_events_by_key.setdefault(key, []).append(event_id)

        if op_type == "OP_SIGNAL_WAIT_CHECK":
            sig_key = signal_address_key(params)
            if sig_key is not None:
                wait_seq = _event_seq(event_id)
                wait_kernel_id = str(ev.get("kernel_id", ""))
                cmp_op = str(params.get("cmp", "EQ"))
                cmp_val = _as_int(params.get("cmp_val"))
                candidate_ids: List[Tuple[int, str]] = []
                for store_ev in stores_by_signal_key.get(sig_key, []):
                    sid = str(store_ev.get("event_id"))
                    sseq = _event_seq(sid)
                    skernel = str(store_ev.get("kernel_id", ""))
                    sval = _as_int((store_ev.get("params", {}) or {}).get("value"))
                    if cmp_val is not None and sval is not None:
                        if not _compare(sval, cmp_op, cmp_val):
                            continue
                    # Avoid introducing self-deadlock cycles in same kernel.
                    if skernel == wait_kernel_id and sseq > wait_seq:
                        continue
                    candidate_ids.append((sseq, sid))
                if candidate_ids:
                    candidate_ids.sort()
                    runtime_deps.add(candidate_ids[0][1])

        if op_type in CONTROL_GATE_OPS_SET and rank >= 0 and aiv_idx >= 0 and not explicit_sync_mode:
            control_gate_by_aiv[aiv_key] = event_id

        if op_type == "OP_RDMA_POST_SEND":
            qp_idx = int(params.get("qp_idx", 0) or 0)
            target_pe = int(params.get("pe", -1))
            qkey = (rank, target_pe, qp_idx)
            rdma_posts.setdefault(qkey, []).append(event_id)
        elif op_type == "OP_RDMA_RING_DOORBELL":
            qp_idx = int(params.get("qp_idx", 0) or 0)
            target_pe = int(params.get("pe", -1))
            qkey = (rank, target_pe, qp_idx)
            rdma_ring_by_queue[qkey] = event_id
        elif op_type == "OP_RDMA_POLL_CQ":
            qp_idx = int(params.get("qp_idx", 0) or 0)
            target_pe = int(params.get("pe", -1))
            qkey = (rank, target_pe, qp_idx)
            for post in rdma_posts.get(qkey, []):
                runtime_deps.add(post)
            ring = rdma_ring_by_queue.get(qkey)
            if ring:
                runtime_deps.add(ring)
        elif op_type == "OP_SDMA_RING_DOORBELL":
            target_pe = int(params.get("pe", -1))
            qkey = (rank, target_pe)
            sdma_ring_by_queue[qkey] = event_id
        elif op_type == "OP_SDMA_POLL_CQ":
            target_pe = int(params.get("pe", -1))
            qkey = (rank, target_pe)
            ring = sdma_ring_by_queue.get(qkey)
            if ring:
                runtime_deps.add(ring)

        if op_type == "OP_PIPE_BARRIER" and rank >= 0 and aiv_idx >= 0:
            pipe_name = _normalize_pipe_name(params.get("pipe", DEFAULT_PIPE_CFG["op_pipe_barrier"]))
            pipe_last = last_pipe_event_by_aiv.get(aiv_key, {})
            if pipe_name == "ALL":
                for dep_id in pipe_last.values():
                    deps.add(dep_id)
            elif pipe_name not in {"UNKNOWN", ""}:
                dep_id = pipe_last.get(pipe_name)
                if dep_id:
                    deps.add(dep_id)

        # SyncAll 语义: 当前 AIV 的全 pipe 汇合点。
        if op_type == "OP_ASCENDC_SYNCALL" and rank >= 0 and aiv_idx >= 0:
            pipe_last = last_pipe_event_by_aiv.get(aiv_key, {})
            for dep_id in pipe_last.values():
                deps.add(dep_id)

        scope_key = _sync_scope_key(ev)
        if scope_key is not None and rank >= 0 and aiv_idx >= 0:
            occ_key = (rank, aiv_idx, scope_key)
            occ_idx = sync_occurrence.get(occ_key, 0)
            sync_occurrence[occ_key] = occ_idx + 1
            group_key = (rank, scope_key, occ_idx)
            sync_groups.setdefault(group_key, []).append(event_id)

            if op_type in {"OP_BARRIER_NOTIFY", "OP_BARRIER_WAIT"}:
                barrier_key = (
                    str(params.get("team", "WORLD")),
                    bool(params.get("vec", False)),
                    occ_idx,
                )
                if op_type == "OP_BARRIER_NOTIFY":
                    barrier_notify_by_occurrence.setdefault(barrier_key, []).append(event_id)
                else:
                    barrier_wait_by_occurrence.setdefault(barrier_key, []).append(event_id)

        ev["deps"] = sorted(deps)
        ev["runtime_deps"] = sorted(runtime_deps)
        pipe_name = lane_pipe
        if rank >= 0 and aiv_idx >= 0 and pipe_name not in {"UNKNOWN", "ALL", ""}:
            last_pipe_event_by_aiv.setdefault(aiv_key, {})[pipe_name] = event_id
        if rank >= 0 and aiv_idx >= 0:
            last_event_by_lane[lane_key] = event_id
            last_in_aiv[aiv_key] = event_id

    for group_event_ids in sync_groups.values():
        arrival_barrier = [
            pre_aiv_by_event[eid]
            for eid in group_event_ids
            if pre_aiv_by_event.get(eid)
        ]
        if not arrival_barrier:
            continue
        for eid in group_event_ids:
            ev = event_by_id[eid]
            deps = set(ev.get("deps", []))
            deps.update(arrival_barrier)
            ev["deps"] = sorted(deps)

    # HardEvent 语义按“计数器/token”配对: 第 k 个 wait 消耗第 k 个 set。
    for key, wait_ids in hard_wait_events_by_key.items():
        set_ids = hard_set_events_by_key.get(key, [])
        for idx, wait_id in enumerate(wait_ids):
            if idx >= len(set_ids):
                continue
            dep_set = set_ids[idx]
            ev = event_by_id.get(wait_id)
            if ev is None:
                continue
            deps = set(ev.get("deps", []))
            deps.add(dep_set)
            ev["deps"] = sorted(deps)

    # CrossCore 同步同样按计数器配对。
    for key, wait_ids in cross_core_wait_events_by_key.items():
        set_ids = cross_core_set_events_by_key.get(key, [])
        for idx, wait_id in enumerate(wait_ids):
            if idx >= len(set_ids):
                continue
            dep_set = set_ids[idx]
            ev = event_by_id.get(wait_id)
            if ev is None:
                continue
            deps = set(ev.get("deps", []))
            deps.add(dep_set)
            ev["deps"] = sorted(deps)

    # barrier_all: wait 需要等待同 occurrence 的全部 notify（跨 rank）。
    for key, wait_ids in barrier_wait_by_occurrence.items():
        notify_ids = barrier_notify_by_occurrence.get(key, [])
        if not notify_ids:
            continue
        for wait_id in wait_ids:
            ev = event_by_id.get(wait_id)
            if ev is None:
                continue
            deps = set(ev.get("deps", []))
            deps.update(notify_ids)
            ev["deps"] = sorted(deps)

    return events
