"""Protobuf 序列化和反序列化"""
import json
import time
from typing import Any, Dict, List, Tuple
from netidsl.codegen.proto import trace_pb2
from netidsl.core.operation import Operation


def _encode_param(value: Any) -> str:
    if value is None:
        return json.dumps({"t": "none", "v": None})
    if isinstance(value, bool):
        return json.dumps({"t": "bool", "v": value})
    if isinstance(value, int):
        return json.dumps({"t": "int", "v": value})
    if isinstance(value, float):
        return json.dumps({"t": "float", "v": value})
    if isinstance(value, str):
        return json.dumps({"t": "str", "v": value})
    if hasattr(value, 'addr') and hasattr(value, 'size'):
        return json.dumps({"t": "buffer", "v": {"addr": value.addr, "size": value.size}})
    return json.dumps({"t": "repr", "v": repr(value)})


def _decode_param(value: str) -> Any:
    try:
        payload = json.loads(value)
        t = payload.get("t")
        v = payload.get("v")
        if t in ("none", "bool", "int", "float", "str"):
            return v
        if t == "buffer":
            return v
        if t == "repr":
            return v
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass
    return value


def serialize_trace(operations: List[Operation], host_context, output_path: str) -> None:
    """将操作序列序列化为 protobuf

    Args:
        operations: 操作列表
        host_context: Host 上下文
        output_path: 输出文件路径
    """
    trace = trace_pb2.Trace()

    # 设置配置
    trace.config.gm_size = host_context.hw_config.gm_size
    trace.config.ub_size = host_context.hw_config.ub_size
    trace.config.aiv_num = host_context.hw_config.aiv_num
    trace.config.ub_dma_max_size = host_context.hw_config.ub_dma_max_size
    trace.config.multi_rank_simulation = host_context.sim_config.multi_rank_simulation

    # 设置元数据
    trace.rank = host_context.rank
    trace.nranks = host_context.nranks
    trace.timestamp = str(int(time.time()))

    # 添加操作
    for op in operations:
        pb_op = trace.operations.add()
        pb_op.op_type = op.op_type
        pb_op.rank = op.rank if op.rank is not None else -1
        pb_op.aiv_idx = op.aiv_idx if op.aiv_idx is not None else -1

        pb_op.params["__meta_level"] = _encode_param(op.level)
        pb_op.params["__meta_kernel_id"] = _encode_param(op.kernel_id)
        pb_op.params["__meta_op_id"] = _encode_param(op.op_id)
        pb_op.params["__meta_parent_op_id"] = _encode_param(op.parent_op_id)
        pb_op.params["__meta_model_status"] = _encode_param(op.model_status)
        pb_op.params["__meta_gap_reason"] = _encode_param(op.gap_reason)

        # 序列化参数
        for k, v in op.params.items():
            pb_op.params[k] = _encode_param(v)

    # 写入文件
    with open(output_path, 'wb') as f:
        f.write(trace.SerializeToString())


def deserialize_trace(input_path: str) -> Tuple[List[Operation], Dict[str, Any]]:
    """从 protobuf 反序列化操作序列

    Args:
        input_path: 输入文件路径

    Returns:
        (operations, config_dict) 元组
    """
    trace = trace_pb2.Trace()

    with open(input_path, 'rb') as f:
        trace.ParseFromString(f.read())

    # 恢复配置
    config = {
        'gm_size': trace.config.gm_size,
        'ub_size': trace.config.ub_size,
        'aiv_num': trace.config.aiv_num,
        'ub_dma_max_size': trace.config.ub_dma_max_size,
        'multi_rank_simulation': trace.config.multi_rank_simulation,
    }

    # 恢复操作
    operations = []
    for pb_op in trace.operations:
        decoded_params = {k: _decode_param(v) for k, v in dict(pb_op.params).items()}
        level = decoded_params.pop("__meta_level", "hardware")
        kernel_id = decoded_params.pop("__meta_kernel_id", None)
        op_id = decoded_params.pop("__meta_op_id", None)
        parent_op_id = decoded_params.pop("__meta_parent_op_id", None)
        model_status = decoded_params.pop("__meta_model_status", "modeled")
        gap_reason = decoded_params.pop("__meta_gap_reason", None)
        op = Operation(
            pb_op.op_type,
            level=level,
            kernel_id=kernel_id,
            op_id=op_id,
            parent_op_id=parent_op_id,
            model_status=model_status,
            gap_reason=gap_reason,
            **decoded_params
        )
        op.rank = pb_op.rank if pb_op.rank >= 0 else None
        op.aiv_idx = pb_op.aiv_idx if pb_op.aiv_idx >= 0 else None
        operations.append(op)

    return operations, config
