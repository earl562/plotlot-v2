"""Replay the signed host's parcel-map reader against two known public footprints."""

import argparse
import math
from pathlib import Path

from plotlot.ingestion.mecklenburg_snapshot import read_parcel_map


def verify(folder: Path) -> None:
    cases = [
        ("12502601", "Charlotte", {"Charlotte": 1.0}),
        ("00504406", None, {"Cornelius": 0.73919, "Huntersville": 0.25873, "Mecklenburg": 0.00209}),
    ]
    for pid, expected_single, expected_shares in cases:
        result = read_parcel_map(folder, pid)
        if result is None or result.jurisdiction_source_sha256 is None:
            raise ValueError(f"No reproducible map evidence for {pid}")
        shares = {area.name: area.fraction for area in result.mapped_areas}
        if (
            result.single_mapped_label != expected_single
            or shares.keys() != expected_shares.keys()
            or not all(
                math.isclose(shares[k], v, abs_tol=0.00001) for k, v in expected_shares.items()
            )
        ):
            raise ValueError(f"Unexpected mapped coverage for {pid}")
        print(result.model_dump_json())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_directory", type=Path)
    verify(parser.parse_args().snapshot_directory)
