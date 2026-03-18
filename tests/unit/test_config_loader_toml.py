from pathlib import Path

import pytest

from netidsl.core.config_loader import load_config


def test_load_toml_file(tmp_path: Path):
    config_file = tmp_path / "netidsl.toml"
    config_file.write_text(
        "\n".join(
            [
                "[hardware]",
                "gm_size = 1024",
                "",
                "[topology]",
                "nranks = 2",
            ]
        ),
        encoding="utf-8",
    )

    cfg = load_config(str(config_file))
    assert cfg["hardware"]["gm_size"] == 1024
    assert cfg["topology"]["nranks"] == 2


def test_load_toml_directory_merges_multi_files(tmp_path: Path):
    (tmp_path / "10-base.toml").write_text(
        "\n".join(
            [
                "[hardware]",
                "gm_size = 1024",
                "",
                "[simulation.latency_ns]",
                "MTE2 = 120",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "20-override.toml").write_text(
        "\n".join(
            [
                "[hardware]",
                "gm_size = 2048",
                "",
                "[simulation.latency_ns]",
                "RDMA = 300",
            ]
        ),
        encoding="utf-8",
    )

    cfg = load_config(str(tmp_path))
    assert cfg["hardware"]["gm_size"] == 2048
    assert cfg["simulation"]["latency_ns"]["MTE2"] == 120
    assert cfg["simulation"]["latency_ns"]["RDMA"] == 300


def test_load_config_rejects_non_toml_file(tmp_path: Path):
    json_file = tmp_path / "config.json"
    json_file.write_text('{"hardware": {"gm_size": 1}}', encoding="utf-8")

    with pytest.raises(ValueError):
        load_config(str(json_file))
