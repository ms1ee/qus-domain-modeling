"""Data splitting and export: split by category to Excel worksheets, and batch CSV export."""

import codecs
import os
import re
from typing import Dict, List

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def _label(value) -> str:
    if pd.isna(value):
        return "空值"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def build_sheet_name(value, used: set) -> str:
    """Create a legal, unique Excel worksheet name from a field value."""
    text = _INVALID_SHEET_CHARS.sub("_", _label(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    if text.lower() == "history":
        text = "History_"
    base = text
    name = text
    index = 1
    lowered = {u.lower() for u in used}
    while name.lower() in lowered:
        suffix = f"_{index}"
        name = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(name)
    return name


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """Split the data by the distinct values of a categorical field."""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    keys = df[field].astype(object).where(df[field].notna(), "空值")
    parts: Dict[str, pd.DataFrame] = {}
    used: set = set()
    for value, subset in df.groupby(keys, sort=False):
        name = build_sheet_name(value, used)
        parts[name] = subset.reset_index(drop=True)
    if not parts:
        raise ValueError("拆分结果为空，没有可导出的数据。")
    return parts


def export_split_to_excel(parts: Dict[str, pd.DataFrame], path: str) -> str:
    """Write each part to its own worksheet of one Excel file."""
    if not parts:
        raise ValueError("没有可导出的工作表。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    try:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for name, frame in parts.items():
                frame.to_excel(writer, sheet_name=name, index=False)
    except OSError as exc:
        raise ValueError(f"写入Excel文件失败：{exc}") from exc
    return path


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",",
               encoding: str = "utf-8-sig") -> str:
    """Export a DataFrame to CSV with the given delimiter and encoding."""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError("不支持的编码格式。") from exc
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    try:
        df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    except OSError as exc:
        raise ValueError(f"写入CSV文件失败：{exc}") from exc
    return path


def batch_export_csv(datasets: Dict[str, pd.DataFrame], directory: str,
                     delimiter: str = ",", encoding: str = "utf-8-sig") -> List[str]:
    """Export several worksheets to CSV files in a directory; returns the written paths."""
    if not datasets:
        raise ValueError("没有可导出的数据。")
    os.makedirs(directory, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for name, frame in datasets.items():
        base = _INVALID_FILE_CHARS.sub("_", str(name)).strip("_") or "数据"
        filename = f"{base}.csv"
        index = 1
        while filename.lower() in used:
            filename = f"{base}_{index}.csv"
            index += 1
        used.add(filename.lower())
        paths.append(export_csv(frame, os.path.join(directory, filename), delimiter, encoding))
    return paths
