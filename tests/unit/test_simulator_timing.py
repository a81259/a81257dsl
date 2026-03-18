from netidsl.simulator.defaults import BANDWIDTH_LOCAL_GBPS, gbps_to_bytes_per_ns
from netidsl.simulator.timing import estimate_duration_ns


def test_copy_duration_scales_with_size():
    small = estimate_duration_ns("MTE2", "OP_COPY_GM2UB", size=1024)
    large = estimate_duration_ns("MTE2", "OP_COPY_GM2UB", size=1024 * 1024)
    assert large > small
    assert small > 0


def test_sync_ops_use_low_latency_override():
    # Sync-like scalar ops are overridden to 10ns base latency.
    assert estimate_duration_ns("SCALAR", "OP_GM_LOAD", size=0) == 10
    assert estimate_duration_ns("SCALAR", "OP_CACHE_LINE_INVALIDATE", size=0) == 10
    # Non-overridden scalar op still uses engine default.
    assert estimate_duration_ns("SCALAR", "OP_UNKNOWN_SCALAR", size=0) == 80


def test_mte_copy_uses_remote_bw_for_remote_hop():
    size = 64 * 1024
    # OP_COPY_GM2UB uses src GM address to determine owner PE.
    local = estimate_duration_ns(
        "MTE2",
        "OP_COPY_GM2UB",
        size=size,
        event={
            "rank": 1,
            "params": {
                "src": (0x11 << 40) + 0x2000,
            },
        },
    )
    remote = estimate_duration_ns(
        "MTE2",
        "OP_COPY_GM2UB",
        size=size,
        event={
            "rank": 1,
            "params": {
                "src": (0x12 << 40) + 0x2000,
            },
        },
    )
    assert remote > local


def test_ub2gm_uses_dst_address_owner_for_locality():
    size = 64 * 1024
    local = estimate_duration_ns(
        "MTE3",
        "OP_COPY_UB2GM",
        size=size,
        event={
            "rank": 2,
            "params": {
                "dst": (0x12 << 40) + 0x5000,
            },
        },
    )
    remote = estimate_duration_ns(
        "MTE3",
        "OP_COPY_UB2GM",
        size=size,
        event={
            "rank": 2,
            "params": {
                "dst": (0x13 << 40) + 0x5000,
            },
        },
    )
    assert remote > local


def test_remote_pe_fallback_marks_transfer_as_remote():
    size = 64 * 1024
    local = estimate_duration_ns(
        "RDMA",
        "OP_RDMA_POST_SEND",
        size=size,
        event={"rank": 0, "remote_pe": 0},
    )
    remote = estimate_duration_ns(
        "RDMA",
        "OP_RDMA_POST_SEND",
        size=size,
        event={"rank": 0, "remote_pe": 2},
    )
    assert remote > local


def test_gbps_conversion_formula_is_bytes_per_ns_equals_gbps_div_8():
    assert gbps_to_bytes_per_ns(512.0) == 64.0
    assert BANDWIDTH_LOCAL_GBPS["MTE2"] == 512.0


def test_estimate_duration_supports_timing_profile_override():
    size = 64 * 1024
    baseline = estimate_duration_ns("MTE2", "OP_COPY_GM2UB", size=size)
    slower = estimate_duration_ns(
        "MTE2",
        "OP_COPY_GM2UB",
        size=size,
        timing_profile={
            "latency_ns": {"MTE2": 120, "OTHER": 100},
            "op_latency_ns": {},
            "bandwidth_local_gbps": {"MTE2": 256.0, "OTHER": 64.0},
            "bandwidth_remote_gbps": {"MTE2": 256.0, "OTHER": 64.0},
        },
    )
    assert slower > baseline
