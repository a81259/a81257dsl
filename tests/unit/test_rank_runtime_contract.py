import netidsl as nl


def _non_null_ranks(ops):
    return {op.rank for op in ops if op.rank is not None}


def test_public_api_exports_rank_runtime():
    assert hasattr(nl, "RankRuntime")
    assert hasattr(nl, "create_runtime")


def test_create_runtime_builds_isolated_rank_contexts():
    rt0 = nl.create_runtime(rank=0, nranks=2)
    rt1 = nl.create_runtime(rank=1, nranks=2)
    try:
        b0_first = rt0.malloc(64, name="b0_first")
        b1_first = rt1.malloc(64, name="b1_first")
        b0_second = rt0.malloc(32, name="b0_second")
        b1_second = rt1.malloc(32, name="b1_second")
        assert rt0.rank == 0
        assert rt1.rank == 1
        assert (b0_second.addr - b0_first.addr) == 64
        assert (b1_second.addr - b1_first.addr) == 64
    finally:
        rt0.finalize()
        rt1.finalize()


def test_runtime_launch_kernel_emits_only_current_rank_ops():
    rt = nl.create_runtime(rank=1, nranks=4)
    try:
        sig = rt.malloc(8, name="sig")

        @nl.kernel
        def k(sig_addr: int):
            nl.signal_set(sig_addr, 1, pe=nl.my_pe())

        ops = rt.launch_kernel(k, args=(sig.addr,), aiv_num=1)
        assert ops
        assert all(op.rank is not None for op in ops)
        assert all(op.rank == 1 for op in ops)
        assert _non_null_ranks(ops) == {1}
    finally:
        rt.finalize()


def test_runtime_launch_ignores_legacy_multi_rank_switch():
    rt = nl.create_runtime(rank=2, nranks=4)
    try:
        sig = rt.malloc(8, name="sig")
        rt.host_ctx.sim_config.multi_rank_simulation = True

        @nl.kernel
        def k(sig_addr: int):
            nl.signal_set(sig_addr, 1, pe=nl.my_pe())

        ops = rt.launch_kernel(k, args=(sig.addr,), aiv_num=1)
        assert ops
        assert all(op.rank is not None for op in ops)
        assert all(op.rank == 2 for op in ops)
        assert _non_null_ranks(ops) == {2}
    finally:
        rt.finalize()


def test_runtime_generate_without_suffix_uses_pb_and_readable_pipeline(monkeypatch):
    calls = {}

    def fake_serialize_trace(operations, host_ctx, pb_path):
        calls["serialize"] = {
            "operations": operations,
            "host_ctx": host_ctx,
            "pb_path": pb_path,
        }

    def fake_generate_readable_from_pb(pb_path, output_path):
        calls["readable"] = {
            "pb_path": pb_path,
            "output_path": output_path,
        }

    monkeypatch.setattr("netidsl.codegen.pb_serializer.serialize_trace", fake_serialize_trace)
    monkeypatch.setattr(nl, "_generate_readable_from_pb", fake_generate_readable_from_pb)

    rt = nl.create_runtime(rank=0, nranks=2)
    try:
        @nl.kernel
        def k():
            pass

        ops = rt.launch_kernel(k, args=(), aiv_num=1)
        assert ops

        output_path = "outputs/runtime_contract_base"
        rt.generate(output_path)

        assert calls["serialize"]["host_ctx"] is rt.host_ctx
        assert calls["serialize"]["operations"]
        assert calls["serialize"]["pb_path"] == "outputs/runtime_contract_base.pb"
        assert calls["readable"] == {
            "pb_path": "outputs/runtime_contract_base.pb",
            "output_path": "outputs/runtime_contract_base",
        }
    finally:
        rt.finalize()


def test_runtime_generate_pb_suffix_uses_original_pb_path(monkeypatch):
    calls = {}

    def fake_serialize_trace(operations, host_ctx, pb_path):
        calls["serialize"] = {
            "operations": operations,
            "host_ctx": host_ctx,
            "pb_path": pb_path,
        }

    def fake_generate_readable_from_pb(pb_path, output_path):
        calls["readable"] = {
            "pb_path": pb_path,
            "output_path": output_path,
        }

    monkeypatch.setattr("netidsl.codegen.pb_serializer.serialize_trace", fake_serialize_trace)
    monkeypatch.setattr(nl, "_generate_readable_from_pb", fake_generate_readable_from_pb)

    rt = nl.create_runtime(rank=1, nranks=2)
    try:
        @nl.kernel
        def k():
            pass

        ops = rt.launch_kernel(k, args=(), aiv_num=1)
        assert ops

        output_path = "outputs/runtime_contract.pb"
        rt.generate(output_path)

        assert calls["serialize"]["host_ctx"] is rt.host_ctx
        assert calls["serialize"]["operations"]
        assert calls["serialize"]["pb_path"] == "outputs/runtime_contract.pb"
        assert calls["readable"] == {
            "pb_path": "outputs/runtime_contract.pb",
            "output_path": "outputs/runtime_contract.pb",
        }
    finally:
        rt.finalize()


def test_runtime_generate_keeps_dotted_basename(monkeypatch):
    calls = {}

    def fake_serialize_trace(operations, host_ctx, pb_path):
        calls["serialize"] = {
            "operations": operations,
            "host_ctx": host_ctx,
            "pb_path": pb_path,
        }

    def fake_generate_readable_from_pb(pb_path, output_path):
        calls["readable"] = {
            "pb_path": pb_path,
            "output_path": output_path,
        }

    monkeypatch.setattr("netidsl.codegen.pb_serializer.serialize_trace", fake_serialize_trace)
    monkeypatch.setattr(nl, "_generate_readable_from_pb", fake_generate_readable_from_pb)

    rt = nl.create_runtime(rank=0, nranks=2)
    try:
        @nl.kernel
        def k():
            pass

        ops = rt.launch_kernel(k, args=(), aiv_num=1)
        assert ops

        output_path = "outputs/runtime.rank0"
        rt.generate(output_path)

        assert calls["serialize"]["pb_path"] == "outputs/runtime.rank0.pb"
        assert calls["readable"] == {
            "pb_path": "outputs/runtime.rank0.pb",
            "output_path": "outputs/runtime.rank0",
        }
    finally:
        rt.finalize()
