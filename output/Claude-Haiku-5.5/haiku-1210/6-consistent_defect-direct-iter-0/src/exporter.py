"""Splitting datasets and exporting to Excel / CSV."""

import os
import re
from typing import Callable, Dict, List, Optional

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
MAX_SHEET_LEN = 31
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')


def legal_sheet_name(value, used: set) -> str:
    """Build a legal, unique Excel worksheet name from a value."""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_LEN]
    if name.lower() == "history":
        name = "History_"
    base = name
    index = 1
    lowered = {item.lower() for item in used}
    while name.lower() in lowered:
        suffix = f"_{index}"
        name = base[:MAX_SHEET_LEN - len(suffix)] + suffix
        index += 1
        lowered = {item.lower() for item in used}
    used.add(name)
    return name


def split_by_column(df: pd.DataFrame, column) -> Dict[str, pd.DataFrame]:
    """Split the dataset by the values of a categorical field."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    parts: Dict[str, pd.DataFrame] = {}
    used: set = set()
    for value, group in df.groupby(column, sort=False, dropna=False):
        key = "空值" if pd.isna(value) else str(value)
        name = legal_sheet_name(key, used)
        parts[name] = group.reset_index(drop=True)
    return parts


def _ensure_parent_dir(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def export_split_excel(parts: Dict[str, pd.DataFrame], path: str,
                       formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> str:
    """Write each part to its own worksheet of one Excel file."""
    if not parts:
        raise ValueError("没有可导出的数据。")
    _ensure_parent_dir(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in parts.items():
            output = formatter(df) if formatter else df
            output.to_excel(writer, sheet_name=name, index=False)
    return path


def _safe_filename(name: str) -> str:
    cleaned = INVALID_FILE_CHARS.sub("_", name).strip()
    return cleaned or "Sheet"


def export_csv_batch(parts: Dict[str, pd.DataFrame], directory: str, delimiter: str,
                     encoding: str, formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None
                     ) -> List[str]:
    """Export each part to an independent CSV file."""
    if not parts:
        raise ValueError("没有可导出的数据。")
    os.makedirs(directory, exist_ok=True)
    files: List[str] = []
    for name, df in parts.items():
        output = formatter(df) if formatter else df
        path = os.path.join(directory, _safe_filename(name) + ".csv")
        output.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        files.append(path)
    return files


def export_dataframe(df: pd.DataFrame, path: str) -> str:
    """Save a single result table as .xlsx or .csv (chosen by extension)."""
    extension = os.path.splitext(path)[1].lower()
    _ensure_parent_dir(path)
    if extension == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    elif extension == ".xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        raise ValueError("仅支持保存为 .xlsx 或 .csv 格式。")
    return path
