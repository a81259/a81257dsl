"""AIV 内置函数"""

from netidsl.device.kernel import get_kernel_context


def get_aiv_idx():
    """获取当前 AIV 索引"""
    return get_kernel_context().aiv_idx


def get_aiv_num():
    """获取 AIV 总数"""
    return get_kernel_context().aiv_num


def my_pe():
    """获取当前 PE 编号"""
    return get_kernel_context().rank


def n_pes():
    """获取 PE 总数"""
    return get_kernel_context().nranks
