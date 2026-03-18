"""SHMEM 对齐版 dispatch+combine 示例（语义建模）。"""

import os
import sys
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../.."))

import netidsl as nl
from netidsl.core.operation import Operation
from netidsl.device.kernel import get_kernel_context
from netidsl.hardware.events import HardwareEvents


def _build_segment_plan(
    aiv_idx: int,
    ep: int,
    expert_per_rank: int,
    total_rows: int,
) -> Tuple[List[Tuple[int, int, int, int]], int]:
    if aiv_idx >= ep:
        return [], 0
    rows_per_group = max(1, total_rows // max(1, expert_per_rank * ep))
    dst_ep = aiv_idx % ep
    plan: List[Tuple[int, int, int, int]] = []
    for group_idx in range(expert_per_rank):
        row_start = group_idx * rows_per_group
        rows = max(1, rows_per_group + (dst_ep % 2))
        plan.append((group_idx, dst_ep, row_start, rows))
    return plan, rows_per_group


def _record_segment_transfer(
    *,
    phase: str,
    direction: str,
    dst_addr: int,
    src_addr: int,
    rows: int,
    logical_row_bytes: int,
    actual_row_bytes: int,
    scale_row_bytes: int,
    peer: int,
    group_idx: int,
    dst_ep: int,
    engine: str = "MTE",
) -> Dict[str, int]:
    logical_bytes = rows * logical_row_bytes
    actual_bytes = rows * actual_row_bytes
    scale_bytes = rows * scale_row_bytes
    remote_addr = nl.peer_ptr(src_addr if direction == "get" else dst_addr, peer)
    ctx = get_kernel_context()
    ctx.record_operation(
        Operation(
            op_type="OP_SEGMENTED_PEER_COPY",
            level="primitive",
            kernel_id=ctx.kernel_id,
            phase=phase,
            group_idx=group_idx,
            dst_ep=dst_ep,
            direction=direction,
            peer=peer,
            engine=engine,
            src=src_addr,
            dst=dst_addr,
            remote_addr=remote_addr,
            rows=rows,
            logical_bytes=logical_bytes,
            actual_bytes=actual_bytes,
            quant_mode="int8_per_token_scale",
            scale_bytes=scale_bytes,
        )
    )
    if direction == "get":
        nl.get_nbi(dst_addr, src_addr, actual_bytes, pe=peer, engine=engine)
    else:
        nl.put_nbi(dst_addr, src_addr, actual_bytes, pe=peer, engine=engine)
    # 对齐 SHMEM dispatch_gmm_combine 的 CopyGMToGM 模式:
    # 每段传输依赖显式 HardEvent/CrossCore/SyncAll 推进, 不在段尾强制 quiet。
    return {
        "logical_bytes": logical_bytes,
        "actual_bytes": actual_bytes,
        "scale_bytes": scale_bytes,
    }


def _emit_claim_stage(
    *,
    name: str,
    stage_id: str,
    group_idx: int,
    unit: str,
    claim_id: str,
    resource: str,
    engine: str,
    direction: str,
    bytes_size: int,
    scope: str,
    evidence: str,
    metrics: Dict[str, int],
) -> None:
    nl.compute_stage(
        name=name,
        unit=unit,
        stage_id=stage_id,
        group_idx=group_idx,
        resource_claims=[
            {
                "claim_id": claim_id,
                "resource": resource,
                "engine": engine,
                "direction": direction,
                "bytes": bytes_size,
                "scope": scope,
                "phase": stage_id,
                "evidence": evidence,
            },
        ],
        metrics=metrics,
    )


def _hard_set(event_id: int, event_type: str, phase: str, group_idx: int, evidence: str) -> None:
    ctx = get_kernel_context()
    prev_parent = ctx.current_primitive_op_id
    try:
        # HardEvent 是显式同步 token, 不应隐式继承前一个 primitive 的 parent。
        ctx.current_primitive_op_id = None
        HardwareEvents.set_flag(
            event_id,
            event_type,
            phase=phase,
            group_idx=group_idx,
            evidence=evidence,
        )
    finally:
        ctx.current_primitive_op_id = prev_parent


def _hard_wait(event_id: int, event_type: str, phase: str, group_idx: int, evidence: str) -> None:
    ctx = get_kernel_context()
    prev_parent = ctx.current_primitive_op_id
    try:
        # HardEvent 是显式同步 token, 不应隐式继承前一个 primitive 的 parent。
        ctx.current_primitive_op_id = None
        HardwareEvents.wait_flag(
            event_id,
            event_type,
            phase=phase,
            group_idx=group_idx,
            evidence=evidence,
        )
    finally:
        ctx.current_primitive_op_id = prev_parent


def dispatch_phase(
    *,
    plan: List[Tuple[int, int, int, int]],
    rank: int,
    ep: int,
    workspace_base: int,
    symmetric_base: int,
    logical_row_bytes: int,
    actual_row_bytes: int,
    scale_row_bytes: int,
) -> None:
    nl.sync_all(phase="dispatch", group_idx=-1, evidence="dispatch_enter")
    nl.cross_core_set_flag(0x2, 0, phase="dispatch", group_idx=-1, evidence="dispatch_bootstrap")
    for group_idx, dst_ep, row_start, rows in plan:
        src_peer = (rank + dst_ep + group_idx) % ep
        transfer = _record_segment_transfer(
            phase="dispatch",
            direction="get",
            dst_addr=workspace_base + row_start * logical_row_bytes,
            src_addr=symmetric_base + row_start * logical_row_bytes,
            rows=rows,
            logical_row_bytes=logical_row_bytes,
            actual_row_bytes=actual_row_bytes,
            scale_row_bytes=scale_row_bytes,
            peer=src_peer,
            group_idx=group_idx,
            dst_ep=dst_ep,
        )
        nl.cross_core_wait_flag(0x2, group_idx, phase="dispatch", group_idx=group_idx, evidence="dispatch_wait_prev")
        nl.sync_all(phase="dispatch", group_idx=group_idx, evidence="dispatch_group_sync")
        nl.cross_core_set_flag(0x2, group_idx + 1, phase="dispatch", group_idx=group_idx, evidence="dispatch_signal_next")
        # 对齐 SHMEM: 本段通信收敛后进入 dispatch 计算，再收敛后开启下一段通信。
        nl.pipe_barrier("PIPE_ALL", phase="dispatch", group_idx=group_idx, evidence="dispatch_pipe_all_before_compute")
        nl.compute_stage(
            name=f"dispatch_transfer_g{group_idx}_ep{dst_ep}",
            unit="AIV",
            stage_id="dispatch",
            group_idx=group_idx,
            resource_claims=[
                {
                    "claim_id": "dispatch_aiv",
                    "resource": "AIV",
                    "engine": "AIV",
                    "direction": "compute",
                    "bytes": transfer["logical_bytes"],
                    "scope": "core_group",
                    "phase": "dispatch",
                },
            ],
            metrics=transfer,
        )
        nl.pipe_barrier("PIPE_ALL", phase="dispatch", group_idx=group_idx, evidence="dispatch_pipe_all_after_compute")


def gmm1_phase(
    *,
    plan: List[Tuple[int, int, int, int]],
    logical_row_bytes: int,
    actual_row_bytes: int,
    scale_row_bytes: int,
) -> None:
    # SHMEM block_mmad_preload_fixpipe.h 初始化事件。
    for slot in (0, 1):
        _hard_set(slot, "MTE1_MTE2", "gmm1", -1, "bootstrap_l1_slot")
        _hard_set(slot, "M_MTE1", "gmm1", -1, "bootstrap_l0_slot")
    _hard_set(0, "FIX_M", "gmm1", -1, "bootstrap_fixpipe")
    _hard_set(0, "FIX_MTE2", "gmm1", -1, "bootstrap_scale_slot")

    # 对齐 dispatch_gmm_combine.h:431, gmm1 等待 dispatch 端 cross-core 通知。
    nl.cross_core_wait_flag(0x2, 0, phase="gmm1", group_idx=-1, evidence="wait_dispatch_cumsum")

    for group_idx, _dst_ep, _row_start, rows in plan:
        logical_bytes = rows * logical_row_bytes
        actual_bytes = rows * actual_row_bytes
        scale_bytes = rows * scale_row_bytes
        metrics = {
            "logical_bytes": logical_bytes,
            "actual_bytes": actual_bytes,
            "scale_bytes": scale_bytes,
        }

        # 对齐 dispatch_gmm_combine.h:458, 每轮进入前检查 cumsum 阶段已就绪。
        nl.cross_core_wait_flag(0x2, 0, phase="gmm1", group_idx=group_idx, evidence="wait_dispatch_group_ready")

        for slot, suffix in ((0, "a"), (1, "b")):
            _hard_wait(slot, "MTE1_MTE2", "gmm1", group_idx, f"wait_l1_slot_{suffix}_free")
            _emit_claim_stage(
                name=f"gmm1_copy_gm2l1_{suffix}_g{group_idx}",
                stage_id="gmm1",
                group_idx=group_idx,
                unit="AIC",
                claim_id=f"gmm1_g2l1_{suffix}",
                resource="MTE2",
                engine="MTE2",
                direction="GM->L1",
                bytes_size=logical_bytes,
                scope="rank",
                evidence=f"copyGmToL1{suffix.upper()}+MTE2_MTE1",
                metrics=metrics,
            )
            _hard_set(slot, "MTE2_MTE1", "gmm1", group_idx, f"signal_l1_{suffix}_ready")

        for slot, suffix in ((0, "a"), (1, "b")):
            _hard_wait(slot, "M_MTE1", "gmm1", group_idx, f"wait_l0_slot_{suffix}_free")
            _hard_wait(slot, "MTE2_MTE1", "gmm1", group_idx, f"wait_l1_{suffix}_ready")
            _emit_claim_stage(
                name=f"gmm1_copy_l12l0_{suffix}_g{group_idx}",
                stage_id="gmm1",
                group_idx=group_idx,
                unit="AIC",
                claim_id=f"gmm1_l12l0_{suffix}",
                resource="MTE1",
                engine="MTE1",
                direction="L1->L0",
                bytes_size=logical_bytes,
                scope="rank",
                evidence=f"copyL1ToL0{suffix.upper()}+MTE1_M",
                metrics=metrics,
            )
            _hard_set(slot, "MTE1_MTE2", "gmm1", group_idx, f"release_l1_slot_{suffix}")
            _hard_set(slot, "MTE1_M", "gmm1", group_idx, f"signal_l0_{suffix}_ready")

        _hard_wait(0, "MTE1_M", "gmm1", group_idx, "wait_l0_a_ready")
        _hard_wait(1, "MTE1_M", "gmm1", group_idx, "wait_l0_b_ready")
        _hard_wait(0, "FIX_M", "gmm1", group_idx, "wait_fixpipe_out_done")
        _emit_claim_stage(
            name=f"gmm1_tile_mmad_g{group_idx}",
            stage_id="gmm1",
            group_idx=group_idx,
            unit="AIC",
            claim_id="gmm1_mmad",
            resource="AIC",
            engine="AIC",
            direction="compute",
            bytes_size=logical_bytes,
            scope="rank",
            evidence="tileMmad+MTE1_M",
            metrics=metrics,
        )
        _hard_set(0, "M_MTE1", "gmm1", group_idx, "release_l0_a_slot")
        _hard_set(1, "M_MTE1", "gmm1", group_idx, "release_l0_b_slot")

        _hard_wait(0, "FIX_MTE2", "gmm1", group_idx, "wait_scale_slot_free")
        _emit_claim_stage(
            name=f"gmm1_copy_gm2l1_scale_g{group_idx}",
            stage_id="gmm1",
            group_idx=group_idx,
            unit="AIC",
            claim_id="gmm1_g2l1_scale",
            resource="MTE2",
            engine="MTE2",
            direction="GM->L1",
            bytes_size=max(1, scale_bytes),
            scope="rank",
            evidence="copyGmToL1S+MTE2_FIX",
            metrics=metrics,
        )
        _hard_set(0, "MTE2_FIX", "gmm1", group_idx, "signal_scale_ready")
        _hard_wait(0, "MTE2_FIX", "gmm1", group_idx, "wait_scale_ready")
        _emit_claim_stage(
            name=f"gmm1_fixpipe_l0c2gm_g{group_idx}",
            stage_id="gmm1",
            group_idx=group_idx,
            unit="AIC",
            claim_id="gmm1_fixpipe_out",
            resource="PIPE_FIX",
            engine="PIPE_FIX",
            direction="L0->GM",
            bytes_size=logical_bytes,
            scope="rank",
            evidence="copyL0CToGm+M_FIX/FIX_M",
            metrics=metrics,
        )
        _hard_set(0, "FIX_M", "gmm1", group_idx, "signal_fixpipe_done")
        _hard_set(0, "FIX_MTE2", "gmm1", group_idx, "release_scale_slot")


def gmm2_phase(
    *,
    plan: List[Tuple[int, int, int, int]],
    logical_row_bytes: int,
    actual_row_bytes: int,
    scale_row_bytes: int,
) -> None:
    # SHMEM block_epilogue_pertoken_swiglu.h 初始化事件。
    for slot in (0, 1):
        _hard_set(slot, "V_MTE2", "gmm2", -1, "bootstrap_ubc_slot")
        _hard_set(slot, "MTE3_V", "gmm2", -1, "bootstrap_ubd_slot")

    # 对齐 dispatch_gmm_combine.h:521, GMM2 开始前 PipeBarrier。
    nl.pipe_barrier("PIPE_ALL", phase="gmm2", group_idx=-1, evidence="gmm2_enter_pipe_all")
    # 对齐 dispatch_gmm_combine.h:557, gmm2 在分段点等待 gmm1 完成。
    nl.cross_core_wait_flag(0x2, 2, phase="gmm2", group_idx=-1, evidence="wait_gmm1_finalize")

    for group_idx, _dst_ep, _row_start, rows in plan:
        slot = group_idx % 2
        logical_bytes = rows * logical_row_bytes
        actual_bytes = rows * actual_row_bytes
        scale_bytes = rows * scale_row_bytes
        metrics = {
            "logical_bytes": logical_bytes,
            "actual_bytes": actual_bytes,
            "scale_bytes": scale_bytes,
        }

        _hard_wait(slot, "V_MTE2", "gmm2", group_idx, "wait_ubc_slot_free")
        _emit_claim_stage(
            name=f"gmm2_copy_gm2ub_g{group_idx}",
            stage_id="gmm2",
            group_idx=group_idx,
            unit="AIV",
            claim_id="gmm2_g2ub",
            resource="MTE2",
            engine="MTE2",
            direction="GM->UB",
            bytes_size=logical_bytes,
            scope="core_group",
            evidence="copyGmToUbC+V_MTE2/MTE2_V",
            metrics=metrics,
        )
        _hard_set(slot, "MTE2_V", "gmm2", group_idx, "signal_ubc_ready")

        _hard_wait(slot, "MTE2_V", "gmm2", group_idx, "wait_ubc_ready")
        nl.pipe_barrier("PIPE_V", phase="gmm2", group_idx=group_idx, evidence="gmm2_vector_pipe_before")
        _emit_claim_stage(
            name=f"gmm2_vector_compute_g{group_idx}",
            stage_id="gmm2",
            group_idx=group_idx,
            unit="AIV",
            claim_id="gmm2_vector",
            resource="AIV",
            engine="AIV",
            direction="compute",
            bytes_size=logical_bytes,
            scope="core_group",
            evidence="Cast/Muls/Exp/Div+S_V/V_S",
            metrics=metrics,
        )
        nl.pipe_barrier("PIPE_V", phase="gmm2", group_idx=group_idx, evidence="gmm2_vector_pipe_after")
        _hard_set(slot, "V_MTE2", "gmm2", group_idx, "release_ubc_slot")

        _hard_wait(slot, "MTE3_V", "gmm2", group_idx, "wait_ubd_slot_free")
        _hard_set(slot, "V_MTE3", "gmm2", group_idx, "signal_ubd_ready")
        _hard_wait(slot, "V_MTE3", "gmm2", group_idx, "wait_ubd_ready")
        _emit_claim_stage(
            name=f"gmm2_copy_ub2gm_data_g{group_idx}",
            stage_id="gmm2",
            group_idx=group_idx,
            unit="AIV",
            claim_id="gmm2_ub2gm_data",
            resource="MTE3",
            engine="MTE3",
            direction="UB->GM",
            bytes_size=actual_bytes,
            scope="core_group",
            evidence="copyUbToGmD+V_MTE3/MTE3_V",
            metrics=metrics,
        )
        _hard_set(slot, "MTE3_V", "gmm2", group_idx, "release_ubd_slot")

        _hard_set(0, "S_MTE3", "gmm2", group_idx, "signal_scale_ready")
        _hard_wait(0, "S_MTE3", "gmm2", group_idx, "wait_scale_ready")
        _emit_claim_stage(
            name=f"gmm2_copy_ub2gm_scale_g{group_idx}",
            stage_id="gmm2",
            group_idx=group_idx,
            unit="AIV",
            claim_id="gmm2_ub2gm_scale",
            resource="MTE3",
            engine="MTE3",
            direction="UB->GM",
            bytes_size=max(1, scale_bytes),
            scope="core_group",
            evidence="copyUbToGmDequantScale+S_MTE3",
            metrics=metrics,
        )

        # 对齐 dispatch_gmm_combine.h:792 combine 的 wait(group_idx/8 + 3)。
        nl.cross_core_set_flag(0x2, group_idx + 3, phase="gmm2", group_idx=group_idx, evidence="signal_combine_group_ready")


def combine_phase(
    *,
    plan: List[Tuple[int, int, int, int]],
    rank: int,
    ep: int,
    workspace_base: int,
    symmetric_base: int,
    sync_base: int,
    logical_row_bytes: int,
    actual_row_bytes: int,
    scale_row_bytes: int,
) -> None:
    nl.sync_all(phase="combine", group_idx=-1, evidence="combine_enter")
    for group_idx, dst_ep, row_start, rows in plan:
        dst_peer = (rank + dst_ep) % ep
        transfer = _record_segment_transfer(
            phase="combine",
            direction="put",
            dst_addr=symmetric_base + row_start * logical_row_bytes,
            src_addr=workspace_base + row_start * logical_row_bytes,
            rows=rows,
            logical_row_bytes=logical_row_bytes,
            actual_row_bytes=actual_row_bytes,
            scale_row_bytes=scale_row_bytes,
            peer=dst_peer,
            group_idx=group_idx,
            dst_ep=dst_ep,
        )
        # combine 语义同样要求先完成通信搬运，再进入后续 AIV 处理。
        nl.pipe_barrier("PIPE_ALL", phase="combine", group_idx=group_idx, evidence="combine_pipe_all_before_compute")
        nl.compute_stage(
            name=f"combine_transfer_g{group_idx}_ep{dst_ep}",
            unit="AIV",
            stage_id="combine",
            group_idx=group_idx,
            resource_claims=[
                {
                    "claim_id": "combine_aiv",
                    "resource": "AIV",
                    "engine": "AIV",
                    "direction": "compute",
                    "bytes": transfer["logical_bytes"],
                    "scope": "core_group",
                    "phase": "combine",
                }
            ],
            metrics=transfer,
        )
        nl.cross_core_wait_flag(0x2, group_idx + 3, phase="combine", group_idx=group_idx, evidence="wait_gmm2_group_ready")
        nl.sync_all(phase="combine", group_idx=group_idx, evidence="combine_group_sync")

    nl.cross_rank_sync(
        sync_base,
        rank_size=ep,
        rank=rank,
        count=len(plan) + 1,
        assume_mode=True,
        accept_next=True,
    )


def run_dispatch_combine_shmem(
    nranks: int = 4,
    aiv_num: int = 4,
    m: int = 64,
    k: int = 128,
    topk: int = 2,
    expert_per_rank: int = 2,
    ub_dma_max_size: int = 1024,
    rank: int = 0,
    output_path: Optional[str] = None,
):
    """运行 SHMEM 语义对齐版 dispatch+combine 示例。"""
    p2p_heap_bases = {pe: ((0x10 + pe) << 40) for pe in range(nranks)}
    rt = nl.create_runtime(rank=rank, nranks=nranks, p2p_heap_bases=p2p_heap_bases)
    try:
        # 这里默认使用较小 DMA 分块, 便于在泳道图中观察 MTE2/MTE3 ping-pong 流水。
        rt.host_ctx.config_simulation(
            wait_assume_strict=True,
        )
        rt.host_ctx.hw_config.set_ub_dma_max_size(ub_dma_max_size)

        total_rows = m * topk
        logical_row_bytes = k * 2  # FP16 语义口径
        scale_row_bytes = 4        # per-token scale
        actual_row_bytes = k + scale_row_bytes  # INT8 + scale

        input_buf = rt.malloc(total_rows * logical_row_bytes + 4096)
        workspace_buf = rt.malloc(total_rows * logical_row_bytes + 4096)
        symmetric_buf = rt.malloc(total_rows * logical_row_bytes + 4096)
        output_buf = rt.malloc(total_rows * logical_row_bytes + 4096)
        sync_buf = rt.malloc(4096)

        @nl.kernel
        def dispatch_combine_kernel(input_buf, workspace_buf, symmetric_buf, output_buf, sync_buf):
            del input_buf, output_buf
            aiv_idx = nl.get_aiv_idx()
            rank = nl.my_pe()
            ep = nl.n_pes()
            plan, _ = _build_segment_plan(aiv_idx, ep, expert_per_rank, total_rows)
            if not plan:
                return

            dispatch_phase(
                plan=plan,
                rank=rank,
                ep=ep,
                workspace_base=workspace_buf.addr,
                symmetric_base=symmetric_buf.addr,
                logical_row_bytes=logical_row_bytes,
                actual_row_bytes=actual_row_bytes,
                scale_row_bytes=scale_row_bytes,
            )
            gmm1_phase(
                plan=plan,
                logical_row_bytes=logical_row_bytes,
                actual_row_bytes=actual_row_bytes,
                scale_row_bytes=scale_row_bytes,
            )
            gmm2_phase(
                plan=plan,
                logical_row_bytes=logical_row_bytes,
                actual_row_bytes=actual_row_bytes,
                scale_row_bytes=scale_row_bytes,
            )
            combine_phase(
                plan=plan,
                rank=rank,
                ep=ep,
                workspace_base=workspace_buf.addr,
                symmetric_base=symmetric_buf.addr,
                sync_base=sync_buf.addr,
                logical_row_bytes=logical_row_bytes,
                actual_row_bytes=actual_row_bytes,
                scale_row_bytes=scale_row_bytes,
            )

        ops = rt.launch_kernel(
            dispatch_combine_kernel,
            args=(input_buf, workspace_buf, symmetric_buf, output_buf, sync_buf),
            aiv_num=aiv_num,
        )
        if output_path:
            rt.generate(output_path)
        return ops
    finally:
        rt.finalize()


if __name__ == "__main__":
    nranks = 4
    total = 0
    for rank in range(nranks):
        output_path = (
            "examples/collective/dispatch_combine_shmem/dispatch_combine_shmem.pb"
            if rank == 0
            else None
        )
        operations = run_dispatch_combine_shmem(
            nranks=nranks,
            rank=rank,
            output_path=output_path,
        )
        total += len(operations)
        print(f"dispatch_combine_shmem rank={rank} completed: {len(operations)} ops")
    print(f"dispatch_combine_shmem total ops: {total}")
