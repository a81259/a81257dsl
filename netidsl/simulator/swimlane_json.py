"""Render scheduled events into swimlane JSON payload."""

from typing import Dict, List, Tuple


def _parse_lane_id(lane_id: str) -> Tuple[int, int, str]:
    # format: r{rank}.aiv{aiv}.{engine}
    parts = lane_id.split(".")
    rank = -1
    aiv = -1
    engine = parts[2] if len(parts) > 2 else "other"
    if len(parts) > 0 and parts[0].startswith("r"):
        try:
            rank = int(parts[0][1:])
        except ValueError:
            rank = -1
    if len(parts) > 1 and parts[1].startswith("aiv"):
        try:
            aiv = int(parts[1][3:])
        except ValueError:
            aiv = -1
    return rank, aiv, engine


def build_swimlane_payload(source_pb: str, scheduled_events: List[Dict]) -> Dict:
    """Build swimlane payload from scheduled events."""
    lanes: List[Dict] = []
    seen = set()
    for ev in scheduled_events:
        lane_id = ev["lane_id"]
        if lane_id in seen:
            continue
        seen.add(lane_id)
        rank, aiv, engine = _parse_lane_id(lane_id)
        lanes.append(
            {
                "id": lane_id,
                "label": "R{0}/AIV{1}/{2}".format(rank, aiv, engine.upper()),
                "rank": rank,
                "aiv_idx": aiv,
                "engine": engine.upper(),
            }
        )

    total_time_ns = max([int(ev.get("end_ns", 0)) for ev in scheduled_events], default=0)
    return {
        "meta": {
            "source_pb": source_pb,
            "time_unit": "ns",
            "version": "mvp-1",
        },
        "lanes": lanes,
        "events": scheduled_events,
        "summary": {
            "total_time_ns": total_time_ns,
            "critical_path_ns": total_time_ns,
            "event_count": len(scheduled_events),
            "lane_count": len(lanes),
        },
    }
