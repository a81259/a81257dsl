"""netidsl.device 导出面一致性测试。"""

import netidsl.device as nd


def test_device_module_exports_core_extended_primitives():
    required = [
        'putmem_signal_nbi', 'sdma_put_nbi', 'roce_put_nbi',
        'wait_until', 'test',
        'barrier', 'barrier_all',
        'team_my_pe', 'team_translate_pe',
    ]
    for name in required:
        assert hasattr(nd, name), f"netidsl.device missing export: {name}"
