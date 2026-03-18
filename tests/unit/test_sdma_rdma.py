"""SDMA/RDMA 引擎路径测试。"""

import pytest

import netidsl as nl


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    nl.finalize()


def _init(nranks: int = 2) -> tuple:
    nl.init(rank=0, nranks=nranks)
    nl.config_hardware(multi_rank_simulation=False)
    src = nl.malloc(1024 * 1024)
    dst = nl.malloc(1024 * 1024)
    return src, dst


def test_sdma_engine():
    src, dst = _init()

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.put_nbi(dst_buf, src_buf, 512 * 1024, pe=1, engine="SDMA")
        nl.quiet()

    operations = nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)
    op_types = [op.op_type for op in operations]

    assert op_types[0] == "OP_KERNEL_START"
    assert op_types[-1] == "OP_KERNEL_END"
    assert "OP_PUT_NBI" in op_types
    assert "OP_SDMA_POST_SEND" in op_types
    assert "OP_PIPE_BARRIER" in op_types
    assert "OP_CACHE_FLUSH" in op_types
    assert "OP_QUIET" in op_types


def test_rdma_engine():
    src, dst = _init()

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.put_nbi(dst_buf, src_buf, 512 * 1024, pe=1, engine="RDMA")
        nl.quiet()

    operations = nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)
    op_types = [op.op_type for op in operations]

    assert op_types[0] == "OP_KERNEL_START"
    assert op_types[-1] == "OP_KERNEL_END"
    assert "OP_PUT_NBI" in op_types
    assert "OP_RDMA_POST_SEND" in op_types
    assert "OP_PIPE_BARRIER" in op_types
    assert "OP_RDMA_POLL_CQ" in op_types
    assert "OP_CACHE_FLUSH" in op_types
    assert "OP_QUIET" in op_types


def test_rdma_poll_expect_head_matches_post_count():
    src, dst = _init()

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        nl.put_nbi(dst_buf, src_buf, 1024, pe=1, engine="RDMA")
        nl.put_nbi(dst_buf, src_buf, 1024, pe=1, engine="RDMA")
        nl.quiet(pe=1, engine="RDMA")

    operations = nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)
    posts = [op for op in operations if op.op_type == "OP_RDMA_POST_SEND" and op.params.get("pe") == 1]
    polls = [op for op in operations if op.op_type == "OP_RDMA_POLL_CQ" and op.params.get("pe") == 1]
    assert [op.params["head"] for op in posts] == [0, 1]
    assert len(polls) == 1
    assert polls[0].params["expect_head"] == len(posts)


def test_rdma_quiet_handle_scope_then_full_scope():
    src, dst = _init(nranks=3)

    @nl.kernel
    def test_kernel(src_buf, dst_buf):
        h1 = nl.put_nbi(dst_buf, src_buf, 1024, pe=1, engine="RDMA")
        nl.put_nbi(dst_buf, src_buf, 1024, pe=2, engine="RDMA")
        nl.quiet(handle=h1)
        nl.quiet()

    operations = nl.launch_kernel(test_kernel, args=(src, dst), aiv_num=1)
    polls = [op for op in operations if op.op_type == "OP_RDMA_POLL_CQ"]
    assert [op.params["pe"] for op in polls] == [1, 2]


def test_explicit_sdma_and_roce_apis():
    src, dst = _init()

    @nl.kernel
    def test_kernel():
        nl.sdma_put_nbi(dst, src, 1024, pe=1)
        nl.sdma_get_nbi(dst, src, 1024, pe=1)
        nl.sdma_quiet()
        nl.roce_put_nbi(dst, src, 512, pe=1)
        nl.roce_get_nbi(dst, src, 512, pe=1)
        nl.handle_wait(pe=1)

    operations = nl.launch_kernel(test_kernel, args=(), aiv_num=1)
    op_types = [op.op_type for op in operations]
    assert "OP_SDMA_PUT_NBI" in op_types
    assert "OP_SDMA_GET_NBI" in op_types
    assert "OP_SDMA_QUIET" in op_types
    assert "OP_ROCE_PUT_NBI" in op_types
    assert "OP_ROCE_GET_NBI" in op_types
    assert "OP_HANDLE_WAIT" in op_types
    assert "OP_SDMA_POST_SEND" in op_types
    assert "OP_RDMA_POST_SEND" in op_types
    assert "OP_RDMA_POLL_CQ" in op_types
