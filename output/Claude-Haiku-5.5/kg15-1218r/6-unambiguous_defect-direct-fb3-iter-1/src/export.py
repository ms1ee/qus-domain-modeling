"""Data splitting by field values and export to Excel / CSV."""

from __future__ import annotations

import os
import re
from typing import Callable, Dict, List, Optional

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
MAX_FILE_NAME_LENGTH = 100
MISSING_KEY_LABEL = "缺失值"

_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

Formatter = Optional[Callable[[pd.DataFrame], pd.DataFrame]]


def _group_label(value) -> str:
    try:
        if pd.isna(value):
            return MISSING_KEY_LABEL
    except (TypeError, ValueError):
        pass
    return str(value)


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """Split the dataset by the values of a categorical field."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    groups: Dict[str, pd.DataFrame] = {}
    for value, group in df.groupby(column, sort=True, dropna=False):
        label = _group_label(value)
        if label in groups:
            groups[label] = pd.concat([groups[label], group])
        else:
            groups[label] = group.copy()
    for label in groups:
        groups[label] = groups[label].reset_index(drop=True)
    return groups


def sanitize_sheet_name(name: str, used: set) -> str:
    """Make a legal Excel worksheet name (max 31 chars, no []:*?/\\, unique)."""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    candidate = text
    counter = 1
    used_lower = {u.lower() for u in used}
    while candidate.lower() in used_lower:
        suffix = f"_{counter}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    return candidate


def sanitize_file_name(name: str) -> str:
    """Make a legal file name from a field value."""
    text = _INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    return text[:MAX_FILE_NAME_LENGTH] or "data"


def _apply(df: pd.DataFrame, formatter: Formatter) -> pd.DataFrame:
    return formatter(df) if formatter is not None else df


def export_groups_to_workbook(groups: Dict[str, pd.DataFrame], path: str,
                              formatter: Formatter = None) -> Dict[str, str]:
    """Write every group as a worksheet of one Excel workbook.

    Returns a mapping: original field value -> worksheet name actually used.
    """
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    used: set = set()
    mapping: Dict[str, str] = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, frame in groups.items():
            sheet = sanitize_sheet_name(key, used)
            used.add(sheet)
            _apply(frame, formatter).to_excel(writer, sheet_name=sheet, index=False)
            mapping[key] = sheet
    return mapping


def export_groups_to_separate_workbooks(groups: Dict[str, pd.DataFrame], directory: str,
                                        formatter: Formatter = None) -> List[str]:
    """Write every group into its own independent Excel file. Returns the file paths."""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    os.makedirs(directory, exist_ok=True)
    used_files: set = set()
    paths: List[str] = []
    for key, frame in groups.items():
        base = sanitize_file_name(key)
        name = base
        counter = 1
        while name.lower() in used_files:
            name = f"{base}_{counter}"
            counter += 1
        used_files.add(name.lower())
        path = os.path.join(directory, name + ".xlsx")
        sheet = sanitize_sheet_name(key, set())
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            _apply(frame, formatter).to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_groups_to_csv(groups: Dict[str, pd.DataFrame], directory: str,
                         encoding: str = "utf-8-sig", sep: str = ",",
                         formatter: Formatter = None) -> List[str]:
    """Write every group into its own CSV file. Returns the file paths."""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    os.makedirs(directory, exist_ok=True)
    used_files: set = set()
    paths: List[str] = []
    for key, frame in groups.items():
        base = sanitize_file_name(key)
        name = base
        counter = 1
        while name.lower() in used_files:
            name = f"{base}_{counter}"
            counter += 1
        used_files.add(name.lower())
        path = os.path.join(directory, name + ".csv")
        _apply(frame, formatter).to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths
