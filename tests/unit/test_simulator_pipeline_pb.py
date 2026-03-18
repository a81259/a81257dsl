from netidsl.simulator.pipeline import simulate_pb_to_swimlane


def test_allgather_pb_can_generate_swimlane_json():
    data = simulate_pb_to_swimlane("examples/collective/allgather/allgather.pb")
    assert data["lanes"]
    assert data["events"]
    assert data["summary"]["total_time_ns"] > 0
    assert all(e["end_ns"] >= e["start_ns"] for e in data["events"])


def test_pipeline_allows_directory_config_override(tmp_path):
    (tmp_path / "10-simulation-override.toml").write_text(
        "\n".join(
            [
                "[simulation.bandwidth_local_gbps]",
                "MTE2 = 64.0",
                "MTE3 = 64.0",
                "",
                "[simulation.bandwidth_remote_gbps]",
                "MTE2 = 64.0",
                "MTE3 = 64.0",
            ]
        ),
        encoding="utf-8",
    )

    baseline = simulate_pb_to_swimlane("examples/collective/allgather/allgather.pb")
    slower = simulate_pb_to_swimlane(
        "examples/collective/allgather/allgather.pb",
        config_path=str(tmp_path),
    )
    assert slower["summary"]["total_time_ns"] > baseline["summary"]["total_time_ns"]
