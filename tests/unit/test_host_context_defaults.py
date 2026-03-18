import netidsl as nl
import pytest
from netidsl.host.context import HostContext


def test_default_heap_base_uses_rank_prefix():
    ctx = HostContext(rank=2, nranks=4)
    assert ctx.heap_base == (0x12 << 40)
    assert ctx.p2p_heap_bases == {
        0: 0x10 << 40,
        1: 0x11 << 40,
        2: 0x12 << 40,
        3: 0x13 << 40,
    }


def test_explicit_zero_heap_base_is_respected():
    ctx = HostContext(
        rank=0,
        nranks=2,
        heap_base=0,
        p2p_heap_bases={0: 0x10 << 40, 1: 0x11 << 40},
    )
    assert ctx.heap_base == 0


def test_runtime_config_can_override_host_address_layout():
    ctx = HostContext(
        rank=1,
        nranks=2,
        runtime_config={
            "host": {
                "address": {
                    "addr_shift": 32,
                    "global_prefix_base": 0x20,
                }
            }
        },
    )
    assert ctx.p2p_heap_bases == {
        0: 0x20 << 32,
        1: 0x21 << 32,
    }
    assert ctx.heap_base == (0x21 << 32)


def test_init_config_path_warns_but_can_still_load(tmp_path):
    config = tmp_path / "legacy.toml"
    config.write_text(
        "\n".join(
            [
                "[hardware]",
                "ub_dma_max_size = 12345",
                "",
                "[simulation]",
                "wait_assume_strict = true",
            ]
        ),
        encoding="utf-8",
    )
    with pytest.warns(DeprecationWarning, match="deprecated"):
        nl.init(rank=0, nranks=2, config_path=str(config))
    try:
        assert nl._host_context.hw_config.ub_dma_max_size == 12345
        assert nl._host_context.sim_config.wait_assume_strict is True
    finally:
        nl.finalize()


def test_load_config_file_warns_and_applies_known_fields(tmp_path):
    config = tmp_path / "legacy.toml"
    config.write_text(
        "\n".join(
            [
                "[hardware]",
                "ub_size = 131072",
                "",
                "[simulation]",
                "wait_assume_strict = true",
            ]
        ),
        encoding="utf-8",
    )
    nl.init(rank=0, nranks=2)
    try:
        with pytest.warns(DeprecationWarning, match="deprecated"):
            loaded = nl.load_config_file(str(config))
        assert loaded["hardware"]["ub_size"] == 131072
        assert nl._host_context.hw_config.ub_size == 131072
        assert nl._host_context.sim_config.wait_assume_strict is True
    finally:
        nl.finalize()


def test_init_defaults_to_single_rank_simulation_mode():
    nl.init(rank=1, nranks=4)
    try:
        assert nl._host_context.sim_config.multi_rank_simulation is False
    finally:
        nl.finalize()


def test_init_can_enable_multi_rank_simulation_explicitly():
    nl.init(rank=0, nranks=2, simulate_all_ranks=True)
    try:
        assert nl._host_context.sim_config.multi_rank_simulation is True
    finally:
        nl.finalize()
