"""Trace 序列化回归测试。"""

from pathlib import Path
import netidsl as nl
from netidsl.codegen.pb_serializer import deserialize_trace


def test_pb_roundtrip_preserves_level_kernel_id_and_param_types(tmp_path: Path):
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    src = nl.malloc(1024)
    dst = nl.malloc(1024)

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.put_nbi(dst_buf, src_buf, 128, pe=1, engine='MTE')
        nl.quiet()

    nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)

    out = tmp_path / "trace.pb"
    nl.generate(str(out))

    ops, _ = deserialize_trace(str(out))
    nl.finalize()

    # kernel 边界与 level/kid/op_id
    assert ops[0].op_type == 'OP_KERNEL_START'
    assert ops[-1].op_type == 'OP_KERNEL_END'
    assert ops[0].level == 'kernel'
    assert ops[-1].level == 'kernel'
    assert ops[0].kernel_id is not None
    assert ops[0].op_id is not None

    # primitive 参数类型
    put_op = next(op for op in ops if op.op_type == 'OP_PUT_NBI')
    assert put_op.level == 'primitive'
    assert isinstance(put_op.params['size'], int)
    assert isinstance(put_op.params['pe'], int)
    assert put_op.model_status == 'modeled'

    # signal_wait_until 的真实 L3 可回放
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)

    @nl.kernel
    def wait_kernel():
        nl.signal_wait_until(0x2000, 'EQ', 1)

    nl.launch_kernel(wait_kernel, args=(), aiv_num=1)
    wait_out = tmp_path / "wait.pb"
    nl.generate(str(wait_out))
    wait_ops, _ = deserialize_trace(str(wait_out))
    nl.finalize()

    wait_primitive = next(op for op in wait_ops if op.op_type == 'OP_SIGNAL_WAIT_UNTIL')
    wait_hw_children = [
        op for op in wait_ops
        if op.level == 'hardware' and op.parent_op_id == wait_primitive.op_id
    ]
    assert wait_hw_children
    assert any(op.op_type == 'OP_SIGNAL_WAIT_CHECK' for op in wait_hw_children)
    assert not any(op.op_type == 'OP_SIGNAL_WAIT_UNTIL_PH' for op in wait_ops)

    # config 中 bool 字段至少经过序列化过程不报错
    assert any(op.op_type == 'OP_QUIET' for op in ops)
