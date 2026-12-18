"""Data splitting by categorical field and export to Excel / CSV."""
import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
MAX_SHEET_NAME_LENGTH = 31
RESERVED_SHEET_NAMES = {"history"}


def legal_sheet_name(value, used: set = None) -> str:
    """Convert a value into a legal Excel worksheet name (unique when used is given)."""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    if used is None:
        return name
    candidate = name
    index = 2
    taken = {n.lower() for n in used} | RESERVED_SHEET_NAMES
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def safe_filename(value) -> str:
    name = re.sub(r'[\\/:*?"<>|\s]+', "_", str(value)).strip("._")
    return name[:80] or "unnamed"


def split_by_field(df: pd.DataFrame, field) -> dict:
    """Split data into a dict {value: sub-DataFrame} by the categorical field."""
    if field not in df.columns:
        raise ValueError(f"拆分字段“{field}”不存在。")
    parts = {}
    for value, subset in df.groupby(field, sort=False, dropna=False):
        key = "缺失值" if pd.isna(value) else str(value)
        if key in parts:
            parts[key] = pd.concat([parts[key], subset])
        else:
            parts[key] = subset.copy()
    if not parts:
        raise ValueError("没有可拆分的数据。")
    return parts


def export_split_excel(parts: dict, out_dir: str, base_name: str) -> list:
    """Write each part to an independent Excel file, using a legal sheet name."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for value, subset in parts.items():
        sheet = legal_sheet_name(value)
        path = os.path.join(out_dir, f"{safe_filename(base_name)}_{safe_filename(value)}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            subset.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_workbook(parts: dict, path: str) -> str:
    """Write all parts into one Excel workbook, one worksheet per value."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for value, subset in parts.items():
            subset.to_excel(writer, sheet_name=legal_sheet_name(value, used), index=False)
    return path


def export_split_csv(parts: dict, out_dir: str, base_name: str,
                     encoding: str = "utf-8-sig", sep: str = ",") -> list:
    """Batch export each part to a CSV file."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for value, subset in parts.items():
        path = os.path.join(out_dir, f"{safe_filename(base_name)}_{safe_filename(value)}.csv")
        subset.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths
