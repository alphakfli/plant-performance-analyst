"""Load a dataset from a workbook or CSV files, write it back to a workbook, and apply Fix data corrections."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from plant_analyst.models import SCHEMA, Dataset, ValidationIssue, normalize, normalize_all, validate_dataset

HEAD_FILL = PatternFill("solid", fgColor="1F3A5F")
HEAD_FONT = Font(bold=True, color="FFFFFF")


def clean_cell(v):
    if v is None or v is pd.NaT:
        return None
    if isinstance(v, float) and (np.isnan(v) or np.isinf(v)):
        return None
    if isinstance(v, pd.Timestamp):
        if pd.isna(v):
            return None
        return v.to_pydatetime() if (v.hour or v.minute or v.second) else v.date()
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return None if np.isnan(v) else float(v)
    return v


def load_files(files: dict[str, bytes]) -> tuple[Dataset, list[ValidationIssue]]:
    """{filename: bytes} from an upload: one workbook with a sheet per table, or one CSV per table."""
    raw: dict[str, pd.DataFrame] = {}
    for fname, content in files.items():
        low = fname.lower()
        if low.endswith((".xlsx", ".xlsm")):
            xl = pd.ExcelFile(io.BytesIO(content))
            for sh in xl.sheet_names:
                key = sh.strip().lower()
                if key in SCHEMA:
                    raw[key] = pd.read_excel(xl, sheet_name=sh)
        elif low.endswith(".csv"):
            key = Path(fname).stem.strip().lower()
            if key in SCHEMA:
                raw[key] = pd.read_csv(io.BytesIO(content))
    data = normalize_all(raw)
    return data, validate_dataset(data)


def load_path(path: str | Path) -> tuple[Dataset, list[ValidationIssue]]:
    p = Path(path)
    if p.is_dir():
        return load_files({f.name: f.read_bytes() for f in sorted(p.glob("*.csv"))})
    return load_files({p.name: p.read_bytes()})


def load_sample(inject_errors: bool = True) -> tuple[Dataset, list[ValidationIssue]]:
    from plant_analyst.sample import build_sample

    data = normalize_all(build_sample(inject_errors=inject_errors))
    return data, validate_dataset(data)


def write_sheet(ws, df: pd.DataFrame, widths: dict[str, int] | None = None) -> None:
    ws.append(list(df.columns))
    for r in df.itertuples(index=False):
        ws.append([clean_cell(x) for x in r])
    for j, col in enumerate(df.columns, start=1):
        c = ws.cell(row=1, column=j)
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        sample = [len(str(x)) for x in df[col].head(60)] if len(df) else []
        ws.column_dimensions[get_column_letter(j)].width = (widths or {}).get(col) or min(46, max(10, max([len(str(col))] + sample) + 2))
        if len(df) and pd.api.types.is_datetime64_any_dtype(df[col]):
            has_time = (df[col].dropna().dt.floor("D") != df[col].dropna()).any()
            fmt = "yyyy-mm-dd hh:mm" if has_time else "yyyy-mm-dd"
            for row in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                row[0].number_format = fmt
    ws.freeze_panes = "A2"


def workbook_bytes(data: Dataset) -> bytes:
    """The whole input dataset as one workbook, a sheet per table (the format the app loads)."""
    wb = Workbook()
    wb.remove(wb.active)
    for name in SCHEMA:
        write_sheet(wb.create_sheet(name[:31]), data[name])
    wb.properties.creator = wb.properties.lastModifiedBy = "openpyxl"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def fixable_tables() -> list[str]:
    return list(SCHEMA)


def table_frame(data: Dataset, name: str) -> pd.DataFrame:
    return data[name].copy()


def apply_fixes(data: Dataset, fixes: dict[str, pd.DataFrame]) -> tuple[Dataset, list[ValidationIssue]]:
    """Replace whole tables with corrected versions, drop blank rows added in the editor, validate again."""
    out = dict(data)
    for name, df in fixes.items():
        if name not in SCHEMA:
            continue
        d = df.copy()
        key = SCHEMA[name][0][0]
        if key in d.columns:
            d = d[d[key].notna() & (d[key].astype(str).str.strip() != "")]
        out[name] = normalize(name, d.reset_index(drop=True))
    return out, validate_dataset(out)
