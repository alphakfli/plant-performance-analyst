"""Write the Power BI star schema (CSV) and the PlantPerformance.pbip project to powerbi/.

    python scripts/export_powerbi.py
    python scripts/export_powerbi.py --data-folder "E:\\work\\powerbi\\data"   # path the model reads the CSVs from
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from plant_analyst.io import load_sample  # noqa: E402
from plant_analyst.powerbi import DEFAULT_DATA_FOLDER, write_powerbi  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "powerbi"))
    ap.add_argument("--data-folder", default=DEFAULT_DATA_FOLDER, help="folder Power BI reads the CSV files from")
    a = ap.parse_args()
    data, _ = load_sample(inject_errors=False)
    print(f"Written {write_powerbi(data, a.out, data_folder=a.data_folder)}")


if __name__ == "__main__":
    main()
