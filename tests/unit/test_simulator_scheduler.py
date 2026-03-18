from netidsl.simulator.scheduler import schedule_events


def test_same_lane_events_do_not_overlap():
    mapped = [
        {
            "event_id": "e0",
            "lane_id": "r0.aiv0.mte2",
            "engine": "MTE2",
            "op_type": "OP_COPY_GM2UB",
            "size": 1024,
            "deps": [],
        },
        {
            "event_id": "e1",
            "lane_id": "r0.aiv0.mte2",
            "engine": "MTE2",
            "op_type": "OP_COPY_GM2UB",
            "size": 1024,
            "deps": ["e0"],
        },
    ]
    out = schedule_events(mapped)
    assert out[1]["start_ns"] >= out[0]["end_ns"]


def test_forward_dependency_is_respected():
    mapped = [
        {
            "event_id": "e0",
            "lane_id": "r0.aiv0.mte2",
            "engine": "MTE2",
            "op_type": "OP_COPY_GM2UB",
            "size": 1024,
            "deps": ["e2"],
        },
        {
            "event_id": "e1",
            "lane_id": "r0.aiv0.mte2",
            "engine": "MTE2",
            "op_type": "OP_COPY_GM2UB",
            "size": 1024,
            "deps": [],
        },
        {
            "event_id": "e2",
            "lane_id": "r0.aiv1.mte2",
            "engine": "MTE2",
            "op_type": "OP_COPY_GM2UB",
            "size": 1024,
            "deps": [],
        },
    ]
    out = schedule_events(mapped)
    by_id = {ev["event_id"]: ev for ev in out}
    assert by_id["e0"]["start_ns"] >= by_id["e2"]["end_ns"]


def test_runtime_deps_are_respected_but_not_required_in_explicit_deps():
    mapped = [
        {
            "event_id": "e0",
            "lane_id": "r0.aiv0.scalar",
            "engine": "SCALAR",
            "op_type": "OP_GM_STORE",
            "size": 4,
            "deps": [],
            "runtime_deps": [],
        },
        {
            "event_id": "e1",
            "lane_id": "r0.aiv1.event",
            "engine": "EVENT",
            "op_type": "OP_SIGNAL_WAIT_CHECK",
            "size": 0,
            "deps": [],
            "runtime_deps": ["e0"],
        },
    ]
    out = schedule_events(mapped)
    by_id = {ev["event_id"]: ev for ev in out}
    assert by_id["e1"]["start_ns"] >= by_id["e0"]["end_ns"]
