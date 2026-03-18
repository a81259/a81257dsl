import netidsl as nl


def test_gm_scalar_ops_recorded_and_ordered():
    nl.init(rank=0, nranks=2)
    nl._host_context.hw_config.multi_rank_simulation = False

    base = nl.malloc(128)

    @nl.kernel
    def k():
        nl.gm_store(base.addr, 7)
        val = nl.gm_load(base.addr)
        assert val == 7
        nl.cache_line_invalidate(base.addr)

    nl.launch_kernel(k, args=(), aiv_num=1)
    ops = nl._host_context.kernels[0]
    types = [op.op_type for op in ops]

    assert 'OP_GM_STORE' in types
    assert 'OP_GM_LOAD' in types
    assert 'OP_CACHE_LINE_INVALIDATE' in types

    assert types.index('OP_GM_STORE') < types.index('OP_GM_LOAD') < types.index('OP_CACHE_LINE_INVALIDATE')


def test_typed_p_g_ops_work_with_remote_pe():
    nl.init(rank=0, nranks=2)
    nl._host_context.hw_config.multi_rank_simulation = False

    base = nl.malloc(128)

    @nl.kernel
    def k():
        nl.int_p(base.addr, 11, pe=1)
        v_i = nl.int_g(base.addr, pe=1)
        nl.float_p(base.addr + 8, 1.5, pe=1)
        v_f = nl.float_g(base.addr + 8, pe=1)
        assert v_i == 11
        assert abs(v_f - 1.5) < 1e-6

    nl.launch_kernel(k, args=(), aiv_num=1)
    ops = nl._host_context.kernels[0]
    types = [op.op_type for op in ops]
    # typed API 复用 gm_store/gm_load 记录
    assert types.count('OP_GM_STORE') >= 2
    assert types.count('OP_GM_LOAD') >= 2
