"""Dependency-aware lane scheduler."""

from collections import defaultdict
from heapq import heappop, heappush
from typing import Dict, List, Optional

from netidsl.simulator.timing import estimate_duration_ns


def _effective_deps(ev: Dict, id_to_idx: Dict[str, int]) -> List[str]:
    merged = []
    seen = set()
    for field in ("deps", "runtime_deps"):
        for dep in ev.get(field, []) or []:
            dep_id = str(dep)
            if dep_id in id_to_idx and dep_id not in seen:
                seen.add(dep_id)
                merged.append(dep_id)
    return merged


def schedule_events(mapped_events: List[Dict], timing_profile: Optional[Dict] = None) -> List[Dict]:
    """Schedule mapped events with lane/resource and dependency constraints."""
    if not mapped_events:
        return []

    id_to_idx: Dict[str, int] = {
        str(ev["event_id"]): idx for idx, ev in enumerate(mapped_events)
    }
    indegree: List[int] = [0 for _ in mapped_events]
    out_edges: Dict[str, List[str]] = defaultdict(list)

    for ev in mapped_events:
        eid = str(ev["event_id"])
        deps = _effective_deps(ev, id_to_idx)
        indegree[id_to_idx[eid]] = len(deps)
        for dep_id in deps:
            out_edges[dep_id].append(eid)

    ready_heap: List[int] = []
    for idx, deg in enumerate(indegree):
        if deg == 0:
            heappush(ready_heap, idx)

    lane_next: Dict[str, int] = {}
    end_by_event: Dict[str, int] = {}
    scheduled_by_idx: List[Dict] = [None for _ in mapped_events]  # type: ignore[list-item]
    scheduled_count = 0

    while ready_heap:
        idx = heappop(ready_heap)
        ev = mapped_events[idx]
        eid = str(ev["event_id"])
        deps = _effective_deps(ev, id_to_idx)
        dep_ready = max([end_by_event.get(dep, 0) for dep in deps], default=0)
        lane_ready = lane_next.get(ev["lane_id"], 0)
        start_ns = max(dep_ready, lane_ready)
        duration_ns = estimate_duration_ns(
            ev.get("engine", "OTHER"),
            ev.get("op_type", "OP_UNKNOWN"),
            size=int(ev.get("size", 0) or 0),
            event=ev,
            timing_profile=timing_profile,
        )
        end_ns = start_ns + duration_ns

        lane_next[ev["lane_id"]] = end_ns
        end_by_event[eid] = end_ns
        scheduled_by_idx[idx] = (
            {
                **ev,
                "start_ns": start_ns,
                "end_ns": end_ns,
                "duration_ns": duration_ns,
            }
        )
        scheduled_count += 1

        for nxt_eid in out_edges.get(eid, []):
            nxt_idx = id_to_idx[nxt_eid]
            indegree[nxt_idx] -= 1
            if indegree[nxt_idx] == 0:
                heappush(ready_heap, nxt_idx)

    if scheduled_count != len(mapped_events):
        raise ValueError("Dependency cycle detected in simulator mapped events.")

    return [ev for ev in scheduled_by_idx if ev is not None]
