"""Reproduce the two-candidate manual limited frontage experiment on a public photo.

See camera_protocol.json, fixed before running. For a private replay use the
same format externally and write output outside any repository.
"""
import argparse
import json
from pathlib import Path

from brickhouse.vision.hypothesis_camera import compare_camera_hypotheses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("protocol", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    protocol = json.loads(args.protocol.read_text())
    output = compare_camera_hypotheses(protocol["hypotheses"], protocol["observations"], priors=protocol["priors"],
                                       **protocol.get("thresholds", {}))
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
