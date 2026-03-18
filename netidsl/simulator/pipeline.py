"""PB to swimlane simulation pipeline."""

from typing import Optional

from netidsl.codegen.pb_serializer import deserialize_trace
from netidsl.simulator.defaults import resolve_simulation_profile
from netidsl.simulator.op_mapper import infer_dependencies, map_operation
from netidsl.simulator.scheduler import schedule_events
from netidsl.simulator.swimlane_json import build_swimlane_payload


def simulate_pb_to_swimlane(pb_path: str, config_path: Optional[str] = None) -> dict:
    """Run simulation pipeline from PB trace to swimlane JSON payload."""
    timing_profile = resolve_simulation_profile(config_path=config_path)
    operations, _ = deserialize_trace(pb_path)
    op_type_by_id = {
        str(op.op_id): op.op_type
        for op in operations
        if getattr(op, "op_id", None)
    }
    op_by_id = {
        str(op.op_id): op
        for op in operations
        if getattr(op, "op_id", None)
    }
    mapped = [
        map_operation(op, seq=idx, op_type_by_id=op_type_by_id, op_by_id=op_by_id)
        for idx, op in enumerate(operations)
        if op.level == "hardware"
    ]
    mapped_with_deps = infer_dependencies(mapped)
    scheduled = schedule_events(mapped_with_deps, timing_profile=timing_profile)
    return build_swimlane_payload(pb_path, scheduled)
