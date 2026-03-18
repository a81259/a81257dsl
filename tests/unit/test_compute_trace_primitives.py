"""compute_stage 原语测试。"""

import netidsl as nl
import pytest


def test_compute_stage_records_resource_claims_fields():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        nl.compute_stage(
            name="gmm1_preload",
            unit="AIC",
            stage_id="gmm1",
            group_idx=0,
            resource_claims=[
                {
                    "resource": "MTE2",
                    "engine": "MTE2",
                    "direction": "GM->L1",
                    "bytes": 262144,
                    "scope": "rank",
                    "phase": "gmm1",
                    "evidence": "MTE2_MTE1",
                }
            ],
            metrics={"logical_bytes": 262144, "actual_bytes": 262144},
        )

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    compute_op = next(op for op in ops if op.op_type == "OP_COMPUTE_STAGE")
    claim_hw_ops = [
        op for op in ops
        if op.level == "hardware"
        and op.parent_op_id == compute_op.op_id
        and op.op_type in {"OP_COPY_GM2L1", "OP_COPY_GM2UB", "OP_COPY_UB2GM", "OP_COPY_L12L0"}
    ]
    assert claim_hw_ops, "compute_stage should emit concrete hardware claim ops"
    assert compute_op.params["unit"] == "AIC"
    assert compute_op.params["stage_id"] == "gmm1"
    assert compute_op.params["group_idx"] == 0
    claim = compute_op.params["resource_claims"][0]
    assert claim["resource"] == "MTE2"
    assert claim["engine"] == "MTE2"
    assert claim["direction"] == "GM->L1"
    assert claim["bytes"] == 262144
    assert claim["scope"] == "rank"
    assert claim_hw_ops[0].op_type == "OP_COPY_GM2L1"
    assert claim_hw_ops[0].params["engine"] == "MTE2"
    assert claim_hw_ops[0].params["size"] == 262144


def test_compute_stage_maps_mte1_l0_to_l1():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        nl.compute_stage(
            name="l0_l1_refill",
            unit="AIC",
            stage_id="gmm_refill",
            group_idx=0,
            resource_claims=[
                {
                    "resource": "MTE1",
                    "engine": "MTE1",
                    "direction": "L0->L1",
                    "bytes": 4096,
                    "scope": "rank",
                    "phase": "gmm_refill",
                }
            ],
        )

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    hw = next(
        op for op in ops
        if op.level == "hardware" and op.op_type == "OP_COPY_L02L1"
    )
    assert hw.params["engine"] == "MTE1"
    assert hw.params["direction"] == "L0->L1"
    assert hw.params["size"] == 4096


def test_compute_stage_maps_fixpipe_l0_to_gm():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        nl.compute_stage(
            name="gmm_fixpipe_store",
            unit="AIC",
            stage_id="gmm1",
            group_idx=0,
            resource_claims=[
                {
                    "resource": "PIPE_FIX",
                    "engine": "PIPE_FIX",
                    "direction": "L0->GM",
                    "bytes": 8192,
                    "scope": "rank",
                    "phase": "gmm1",
                    "evidence": "copyL0CToGm",
                }
            ],
        )

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    hw = next(
        op for op in ops
        if op.level == "hardware" and op.op_type == "OP_FIXPIPE_L0C2GM"
    )
    assert hw.params["engine"] == "PIPE_FIX"
    assert hw.params["direction"] == "L0->GM"
    assert hw.params["size"] == 8192


def test_compute_stage_supports_parallel_aic_aiv_claims():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        nl.compute_stage(
            name="dispatch_copy",
            unit="AIV",
            stage_id="dispatch_g0",
            group_idx=0,
            resource_claims=[
                {
                    "resource": "MTE2",
                    "engine": "MTE2",
                    "direction": "GM->UB",
                    "bytes": 65536,
                    "scope": "core_group",
                    "phase": "dispatch",
                    "evidence": "MTE3_MTE2",
                },
                {
                    "resource": "MTE3",
                    "engine": "MTE3",
                    "direction": "UB->GM",
                    "bytes": 65536,
                    "scope": "core_group",
                    "phase": "dispatch",
                    "evidence": "MTE2_MTE3",
                },
            ],
        )
        nl.compute_stage(
            name="gmm_preload",
            unit="AIC",
            stage_id="dispatch_g0",
            group_idx=0,
            resource_claims=[
                {
                    "resource": "MTE1",
                    "engine": "MTE1",
                    "direction": "L1->L0",
                    "bytes": 131072,
                    "scope": "rank",
                    "phase": "gmm1",
                    "evidence": "MTE1_M",
                }
            ],
        )

    ops = nl.launch_kernel(k, args=(), aiv_num=1)
    compute_ops = [op for op in ops if op.op_type == "OP_COMPUTE_STAGE"]
    assert len(compute_ops) == 2
    units = {op.params["unit"] for op in compute_ops}
    assert units == {"AIC", "AIV"}

    resources = set()
    for op in compute_ops:
        for claim in op.params["resource_claims"]:
            resources.add(claim["resource"])
    assert {"MTE1", "MTE2", "MTE3"}.issubset(resources)


def test_compute_stage_rejects_legacy_dependency_fields():
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def k():
        with pytest.raises(ValueError, match="legacy resource_claim fields"):
            nl.compute_stage(
                name="dispatch_g0",
                unit="AIV",
                stage_id="dispatch",
                group_idx=0,
                resource_claims=[
                    {
                        "claim_id": "mte2",
                        "resource": "MTE2",
                        "engine": "MTE2",
                        "direction": "GM->UB",
                        "bytes": 128,
                        "scope": "core_group",
                        "phase": "dispatch",
                    },
                    {
                        "claim_id": "mte3",
                        "resource": "MTE3",
                        "engine": "MTE3",
                        "direction": "UB->GM",
                        "bytes": 128,
                        "scope": "core_group",
                        "phase": "dispatch",
                        "depends_on": ["mte2"],
                    },
                ],
            )

        with pytest.raises(TypeError, match="unexpected keyword argument 'deps'"):
            nl.compute_stage(
                name="gmm1_g0",
                unit="AIC",
                stage_id="gmm1",
                group_idx=0,
                deps=["dispatch_g0"],
                resource_claims=[
                    {
                        "claim_id": "aic",
                        "resource": "AIC",
                        "engine": "AIC",
                        "direction": "compute",
                        "bytes": 256,
                        "scope": "rank",
                        "phase": "gmm1",
                    }
                ],
            )

        with pytest.raises(TypeError, match="unexpected keyword argument 'schedule_by_deps'"):
            nl.compute_stage(
                name="gmm2_g0",
                unit="AIV",
                stage_id="gmm2",
                group_idx=0,
                schedule_by_deps=True,
                resource_claims=[
                    {
                        "claim_id": "aiv",
                        "resource": "AIV",
                        "engine": "AIV",
                        "direction": "compute",
                        "bytes": 128,
                        "scope": "core_group",
                        "phase": "gmm2",
                    }
                ],
            )

    nl.launch_kernel(k, args=(), aiv_num=1)
