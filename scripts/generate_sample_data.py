"""Write the fictional sample dataset to samples/ (one CSV per table plus one workbook).

    python scripts/generate_sample_data.py                 # default seed, with a few deliberate data errors
    python scripts/generate_sample_data.py --clean         # no deliberate data errors
    python scripts/generate_sample_data.py --seed 7 --out samples/alt
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from plant_analyst.sample import write_sample  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "samples"), help="output folder (default: samples/)")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--clean", action="store_true", help="leave out the deliberate data-entry errors")
    a = ap.parse_args()
    tables = write_sample(a.out, seed=a.seed, inject_errors=not a.clean)
    for name, df in tables.items():
        print(f"{name:18s} {len(df):>7,} rows")
    print(f"Written to {Path(a.out).resolve()}")


if __name__ == "__main__":
    main()
