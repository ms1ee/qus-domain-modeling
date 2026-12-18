"""Split datasets by field values and export the parts to Excel or CSV."""

from __future__ import annotations

import os
import re
from typing import Callable, Dict, List, Optional

import pandas as pd

from data_io import ensure_parent_dir, validate_encoding

MAX_SHEET_NAME_LENGTH = 31
MAX_EXCEL_SHEETS = 255
MAX_FILE_NAME_LENGTH = 100
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:\*\?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

Formatter = Optional[Callable[[pd.DataFrame], pd.DataFrame]]


def value_key(value) -> str:
    if pd.isna(value):
        return "空值"
    return str(value)


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """Split the dataset by the distinct values of `column`."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    keys = df[column].map(value_key)
    parts: Dict[str, pd.DataFrame] = {}
    for key, part in df.groupby(keys, sort=False):
        parts[str(key)] = part.reset_index(drop=True)
    if not parts:
        raise ValueError("数据为空，无法拆分。")
    return parts


def legal_sheet_name(value, used: set) -> str:
    """Convert a field value into a legal, unique Excel worksheet name."""
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'").strip()
    name = (name or "空值")[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def safe_file_name(value, used: set) -> str:
    """Convert a field value into a legal, unique file name (without extension)."""
    name = _INVALID_FILE_CHARS.sub("_", str(value)).strip(" .") or "空值"
    name = name[:MAX_FILE_NAME_LENGTH]
    candidate = name
    index = 1
    while candidate.lower() in used:
        candidate = f"{name}_{index}"
        index += 1
    used.add(candidate.lower())
    return candidate


def _apply(part: pd.DataFrame, formatter: Formatter) -> pd.DataFrame:
    return formatter(part) if formatter else part


def export_split_workbook(parts: Dict[str, pd.DataFrame], path: str,
                          formatter: Formatter = None) -> List[str]:
    """Export all parts into one Excel workbook, one worksheet per field value."""
    if not parts:
        raise ValueError("没有可导出的数据。")
    if len(parts) > MAX_EXCEL_SHEETS:
        raise ValueError(f"拆分后工作表数量为 {len(parts)}，超过 Excel 上限 {MAX_EXCEL_SHEETS}，"
                         "请选择取值较少的字段。")
    ensure_parent_dir(path)
    used: set = set()
    names: List[str] = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, part in parts.items():
            sheet = legal_sheet_name(key, used)
            _apply(part, formatter).to_excel(writer, sheet_name=sheet, index=False)
            names.append(sheet)
    return names


def export_split_files(parts: Dict[str, pd.DataFrame], directory: str,
                       formatter: Formatter = None) -> List[str]:
    """Export every part as an independent Excel file."""
    if not parts:
        raise ValueError("没有可导出的数据。")
    os.makedirs(directory, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for key, part in parts.items():
        name = safe_file_name(key, used)
        path = os.path.join(directory, f"{name}.xlsx")
        _apply(part, formatter).to_excel(path, index=False, engine="openpyxl")
        paths.append(path)
    return paths


def export_split_csv(parts: Dict[str, pd.DataFrame], directory: str, sep: str = ",",
                     encoding: str = "utf-8-sig", formatter: Formatter = None) -> List[str]:
    """Batch export every part to a CSV file with the given delimiter and encoding."""
    if not parts:
        raise ValueError("没有可导出的数据。")
    validate_encoding(encoding)
    os.makedirs(directory, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for key, part in parts.items():
        name = safe_file_name(key, used)
        path = os.path.join(directory, f"{name}.csv")
        _apply(part, formatter).to_csv(path, sep=sep, index=False, encoding=encoding)
        paths.append(path)
    return paths
