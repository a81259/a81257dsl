import json
import subprocess
import sys
from pathlib import Path


def test_cli_generates_output_json(tmp_path: Path):
    out = tmp_path / "allgather_swimlane.json"
    cmd = [
        sys.executable,
        "tools/pb_swimlane_sim.py",
        "--input",
        "examples/collective/allgather/allgather.pb",
        "--output",
        str(out),
    ]
    subprocess.run(cmd, check=True)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert "lanes" in data and "events" in data


def test_cli_accepts_toml_config_directory(tmp_path: Path):
    out = tmp_path / "allgather_swimlane_with_cfg.json"
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "10-simulation-override.toml").write_text(
        "\n".join(
            [
                "[simulation.bandwidth_local_gbps]",
                "MTE2 = 64.0",
                "",
                "[simulation.bandwidth_remote_gbps]",
                "MTE2 = 64.0",
            ]
        ),
        encoding="utf-8",
    )
    cmd = [
        sys.executable,
        "tools/pb_swimlane_sim.py",
        "--input",
        "examples/collective/allgather/allgather.pb",
        "--output",
        str(out),
        "--config",
        str(cfg_dir),
    ]
    subprocess.run(cmd, check=True)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert "summary" in data
