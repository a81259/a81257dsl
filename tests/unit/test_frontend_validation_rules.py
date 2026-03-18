import pytest
import netidsl as nl


def _init() -> None:
    nl.init(rank=0, nranks=2)
    nl.config_hardware(multi_rank_simulation=False)


def _finalize() -> None:
    nl.finalize()


def test_put_nbi_rejects_non_positive_size() -> None:
    _init()
    src = nl.malloc(16)
    dst = nl.malloc(16)

    @nl.kernel
    def k():
        nl.put_nbi(dst, src, 0, pe=1, engine="MTE")

    with pytest.raises(ValueError, match="size"):
        nl.launch_kernel(k, args=(), aiv_num=1)
    _finalize()


def test_put_nbi_rejects_invalid_pe() -> None:
    _init()
    src = nl.malloc(16)
    dst = nl.malloc(16)

    @nl.kernel
    def k():
        nl.put_nbi(dst, src, 8, pe=7, engine="RDMA")

    with pytest.raises(ValueError, match="pe"):
        nl.launch_kernel(k, args=(), aiv_num=1)
    _finalize()


def test_signal_wait_until_rejects_invalid_cmp() -> None:
    _init()
    sig = nl.malloc(8)

    @nl.kernel
    def k():
        nl.signal_wait_until(sig, "BAD", 1)

    with pytest.raises(ValueError, match="Unsupported comparator"):
        nl.launch_kernel(k, args=(), aiv_num=1)
    _finalize()
