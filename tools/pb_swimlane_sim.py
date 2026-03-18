"""CLI: convert NetiDSL PB trace into swimlane JSON."""

import argparse
import json
from pathlib import Path

from netidsl.simulator.pipeline import simulate_pb_to_swimlane


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate PB trace and export swimlane JSON.")
    parser.add_argument("--input", required=True, help="Input PB trace path.")
    parser.add_argument("--output", required=True, help="Output swimlane JSON path.")
    parser.add_argument("--config", required=False, help="TOML config file or config directory.")
    args = parser.parse_args()

    payload = simulate_pb_to_swimlane(args.input, config_path=args.config)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
