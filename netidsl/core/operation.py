"""Operation 类 - 操作表示"""


class Operation:
    """表示一个硬件操作"""

    def __init__(
        self,
        op_type,
        level='hardware',
        kernel_id=None,
        op_id=None,
        parent_op_id=None,
        model_status='modeled',
        gap_reason=None,
        **kwargs,
    ):
        self.op_type = op_type  # 'OP_MTE_PUT_NBI', 'OP_BARRIER', etc.
        self.level = level  # 'kernel' | 'primitive' | 'hardware'
        self.kernel_id = kernel_id
        self.op_id = op_id
        self.parent_op_id = parent_op_id
        self.model_status = model_status  # 'modeled' | 'placeholder' | 'unmodeled'
        self.gap_reason = gap_reason
        self.params = kwargs
        self.aiv_idx = None  # 哪个 AIV 执行
        self.rank = None  # 哪个 rank 执行

    def __repr__(self):
        return (
            f"Operation({self.op_type}, level={self.level}, kernel_id={self.kernel_id}, "
            f"op_id={self.op_id}, parent_op_id={self.parent_op_id}, model_status={self.model_status}, "
            f"gap_reason={self.gap_reason}, "
            f"rank={self.rank}, aiv={self.aiv_idx}, params={self.params})"
        )
