"""Data splitting by categorical values and Excel export."""

from __future__ import annotations

import os
import re

import pandas as pd
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from src import data_processor

SPLIT_MODES = ("sheets", "files")
MAX_SHEET_LEN = 31
SHEET_INVALID = re.compile(r"[\\/*?:\[\]]")
FILE_INVALID = re.compile(r'[\\/*?:\[\]"<>|]')


def _unique_name(name: str, used, max_len: int) -> str:
    used_lower = {u.lower() for u in used}
    base = name[:max_len]
    candidate = base
    idx = 1
    while candidate.lower() in used_lower:
        suffix = f"_{idx}"
        candidate = base[:max_len - len(suffix)] + suffix
        idx += 1
    return candidate


def sanitize_sheet_name(value, used=()) -> tuple[str, bool]:
    """Turn a category value into a legal, unique Excel worksheet name.

    Returns (sheet_name, renamed_flag).
    """
    raw = str(value)
    cleaned = SHEET_INVALID.sub("_", raw).strip().strip("'").strip()
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:MAX_SHEET_LEN]
    final = _unique_name(cleaned, list(used), MAX_SHEET_LEN)
    return final, final != raw


def sanitize_filename(value, used=()) -> tuple[str, bool]:
    """Turn a category value into a legal, unique file base name. Returns (name, renamed_flag)."""
    raw = str(value)
    cleaned = FILE_INVALID.sub("_", raw).strip(" .") or "Sheet"
    final = _unique_name(cleaned[:100], list(used), 100)
    return final, final != raw


def split_by_column(df: pd.DataFrame, column: str) -> dict[str, pd.DataFrame]:
    """Split df into groups by the values of `column` (missing values form group "缺失值")."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    keys = df[column].map(lambda v: "缺失值" if pd.isna(v) else str(v))
    groups: dict[str, pd.DataFrame] = {}
    for key in keys.unique():
        groups[key] = df[keys == key].reset_index(drop=True)
    return groups


def _ensure_xlsx(path: str) -> str:
    path = path.strip()
    if not path:
        raise ValueError("输出路径不能为空。")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    return path


def _ensure_parent(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _write_sheet(writer, df: pd.DataFrame, sheet_name: str) -> None:
    df.to_excel(writer, sheet_name=sheet_name, index=False)
    ws = writer.sheets[sheet_name]
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for idx, col in enumerate(df.columns, start=1):
        values = [str(col)] + [str(v) for v in df[col].head(300).tolist()]
        width = min(max(len(v) for v in values) + 2, 60)
        ws.column_dimensions[get_column_letter(idx)].width = max(width, 8)


def save_dataframe(df: pd.DataFrame, path: str, sheet_name: str = "数据") -> str:
    """Save a DataFrame to a single-sheet Excel file. Returns the absolute path."""
    path = _ensure_xlsx(path)
    _ensure_parent(path)
    name, _ = sanitize_sheet_name(sheet_name)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        _write_sheet(writer, df, name)
    return os.path.abspath(path)


def export_split(df: pd.DataFrame, column: str, output_path: str, mode: str = "sheets",
                 format_config: dict | None = None) -> list[dict]:
    """Split by a categorical field and export.

    mode "sheets": one workbook, one worksheet per category.
    mode "files": one independent Excel file per category inside output_path (a directory).
    Returns a list of dicts: {"category", "location", "renamed"}.
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if mode not in SPLIT_MODES:
        raise ValueError(f"不支持的导出方式：{mode}")
    data = data_processor.apply_format_config(df, format_config) if format_config else df
    groups = split_by_column(data, column)
    if not groups:
        raise ValueError("没有可导出的数据。")

    results: list[dict] = []
    if mode == "sheets":
        path = _ensure_xlsx(output_path)
        _ensure_parent(path)
        used: list[str] = []
        plan = []
        for category, sub in groups.items():
            sheet, renamed = sanitize_sheet_name(category, used)
            used.append(sheet)
            plan.append((category, sheet, renamed, sub))
        abs_path = os.path.abspath(path)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for category, sheet, renamed, sub in plan:
                _write_sheet(writer, sub, sheet)
                results.append({
                    "category": category,
                    "location": f"{abs_path} / 工作表“{sheet}”",
                    "renamed": renamed,
                })
    else:
        directory = os.path.abspath(output_path)
        os.makedirs(directory, exist_ok=True)
        used_bases: list[str] = []
        for category, sub in groups.items():
            base, renamed = sanitize_filename(category, used_bases)
            used_bases.append(base)
            sheet, _ = sanitize_sheet_name(category)
            file_path = os.path.join(directory, f"{base}.xlsx")
            with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
                _write_sheet(writer, sub, sheet)
            results.append({"category": category, "location": file_path, "renamed": renamed})
    return results
