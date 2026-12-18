"""Data splitting by field values and Excel export."""

import os
import re
from typing import Dict, List, Optional

import pandas as pd

from data_processor import apply_format_rules

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
MAX_SHEET_LEN = 31


def _make_unique(name: str, used: List[str], max_len: int) -> str:
    """Return name (truncated to max_len) made unique against used names (case-insensitive)."""
    base = name[:max_len]
    used_lower = {u.lower() for u in used}
    candidate = base
    counter = 1
    while candidate.lower() in used_lower:
        suffix = f"_{counter}"
        candidate = base[:max_len - len(suffix)] + suffix
        counter += 1
    return candidate


def sanitize_sheet_name(value, used: Optional[List[str]] = None) -> str:
    """Convert a field value into a legal Excel worksheet name."""
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    return _make_unique(text, list(used or []), MAX_SHEET_LEN)


def _safe_file_name(value) -> str:
    text = INVALID_FILE_CHARS.sub("_", str(value)).strip()
    return text or "未命名"


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """Split a DataFrame into groups keyed by the string form of the field value."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    groups: Dict[str, pd.DataFrame] = {}
    for key, sub in df.groupby(column, sort=False):
        groups[str(key)] = sub.reset_index(drop=True)
    return groups


def export_split(df: pd.DataFrame, column: str, output_dir: str,
                 format_rules: Optional[Dict] = None,
                 single_workbook: bool = False) -> List[str]:
    """Split by field values and export.

    Default: one independent Excel file per value, worksheet named by the value.
    single_workbook=True: one Excel file with one worksheet per value.
    Returns the list of written file paths.
    """
    groups = split_by_column(df, column)
    if not groups:
        raise ValueError("拆分结果为空，请检查字段数据。")
    if format_rules:
        groups = {k: apply_format_rules(v, format_rules) for k, v in groups.items()}
    os.makedirs(output_dir, exist_ok=True)
    written: List[str] = []

    if single_workbook:
        path = os.path.join(output_dir, f"split_{_safe_file_name(column)}.xlsx")
        used: List[str] = []
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for key, sub in groups.items():
                sheet = sanitize_sheet_name(key, used)
                used.append(sheet)
                sub.to_excel(writer, sheet_name=sheet, index=False)
        written.append(path)
        return written

    used_files: List[str] = []
    for key, sub in groups.items():
        file_base = _make_unique(_safe_file_name(key), used_files, 200)
        used_files.append(file_base)
        path = os.path.join(output_dir, f"{file_base}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            sub.to_excel(writer, sheet_name=sanitize_sheet_name(key), index=False)
        written.append(path)
    return written


def export_dataframe(df: pd.DataFrame, path: str, format_rules: Optional[Dict] = None) -> str:
    """Export a DataFrame to a single-sheet Excel file and return the final path."""
    if not path:
        raise ValueError("导出路径不能为空。")
    if not path.lower().endswith(".xlsx"):
        path = path + ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    data = apply_format_rules(df, format_rules) if format_rules else df
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name="Sheet1", index=False)
    return path
