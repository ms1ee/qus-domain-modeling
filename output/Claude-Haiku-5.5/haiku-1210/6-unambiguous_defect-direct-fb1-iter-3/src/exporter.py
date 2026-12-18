"""Data splitting and export (Excel / CSV)."""
import os
import re
from typing import Dict, List, Set

import pandas as pd

_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
MAX_SHEET_NAME_LENGTH = 31
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]')


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """Split a dataset by the values of a categorical field. Missing values become '缺失值'."""
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")
    groups: Dict[str, pd.DataFrame] = {}
    for value, sub in df.groupby(column, dropna=False, sort=False):
        key = "缺失值" if pd.isna(value) else str(value)
        groups[key] = sub.copy()
    if not groups:
        raise ValueError("没有可拆分的数据。")
    return groups


def is_legal_sheet_name(name: str) -> bool:
    return (
        bool(name)
        and len(name) <= MAX_SHEET_NAME_LENGTH
        and not _INVALID_SHEET_CHARS.search(name)
        and not name.startswith("'")
        and not name.endswith("'")
    )


def make_sheet_name(value: str, used: Set[str]) -> str:
    """Turn a field value into a legal, unique Excel worksheet name."""
    if is_legal_sheet_name(value) and value.lower() not in {u.lower() for u in used}:
        used.add(value)
        return value
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    i = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{i}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        i += 1
    used.add(candidate)
    return candidate


def _safe_filename(key: str) -> str:
    cleaned = _INVALID_FILE_CHARS.sub("_", key).strip("_")
    return cleaned or "未命名"


def export_split_excel(groups: Dict[str, pd.DataFrame], output_dir: str,
                       base_name: str, mode: str = "workbook") -> List[str]:
    """Export split groups to Excel.

    mode='workbook': one workbook, one worksheet per value (sheet named by legal value).
    mode='files'   : one independent Excel file per value.
    """
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    paths: List[str] = []
    if mode == "workbook":
        path = os.path.join(output_dir, f"{base_name}.xlsx")
        used: Set[str] = set()
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for key, sub in groups.items():
                sheet = make_sheet_name(key, used)
                sub.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    elif mode == "files":
        for key, sub in groups.items():
            path = os.path.join(output_dir, f"{base_name}_{_safe_filename(key)}.xlsx")
            sheet = make_sheet_name(key, set())
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                sub.to_excel(writer, sheet_name=sheet, index=False)
            paths.append(path)
    else:
        raise ValueError("导出模式必须为 'workbook' 或 'files'。")
    return paths


def export_csv(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
               encoding: str = "utf-8-sig", sep: str = ",") -> List[str]:
    """Batch export to CSV. A group with empty key is exported as '<base_name>.csv'."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    paths: List[str] = []
    for key, sub in groups.items():
        filename = f"{base_name}.csv" if key == "" else f"{base_name}_{_safe_filename(key)}.csv"
        path = os.path.join(output_dir, filename)
        sub.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths


def export_dataframe_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1") -> str:
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=make_sheet_name(sheet_name, set()), index=False)
    return path


def export_dataframe_csv(df: pd.DataFrame, path: str, sep: str = ",",
                         encoding: str = "utf-8-sig") -> str:
    if not path.lower().endswith(".csv"):
        path += ".csv"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, index=False, sep=sep, encoding=encoding)
    return path
