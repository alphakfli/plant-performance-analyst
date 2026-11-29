"""Write the one-page findings PDF and the Excel analysis workbook for the sample season to docs/ and output/.

    python scripts/make_reports.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from plant_analyst.io import load_sample  # noqa: E402
from plant_analyst.reports import excel_report, findings_pdf  # noqa: E402


def main() -> None:
    data, _ = load_sample(inject_errors=False)
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "output").mkdir(exist_ok=True)
    (ROOT / "docs" / "findings_one_page.pdf").write_bytes(findings_pdf(data))
    (ROOT / "output" / "plant_performance_analysis.xlsx").write_bytes(excel_report(data))
    print("Written docs/findings_one_page.pdf and output/plant_performance_analysis.xlsx")


if __name__ == "__main__":
    main()
