"""Excel/CSV input-output, worksheet information, data preview and rule-based split export."""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Set

import pandas as pd

from src import data_processor as dp
from src.data_processor import FormattingRule

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
MAX_SHEET_NAME_LENGTH = 31
MAX_FILE_STEM_LENGTH = 80
EMPTY_GROUP_NAME = "空值"
_SHEET_INVALID_CHARS = re.compile(r"[\[\]:*?/\\]")
_FILE_INVALID_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


def normalize_path(raw: str) -> str:
    """Strip whitespace and surrounding quotes from a user-entered path."""
    return raw.strip().strip('"').strip("'").strip()


def validate_excel_path(raw_path: str) -> str:
    """Validate that the path exists and has a supported Excel extension."""
    path = normalize_path(raw_path)
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def _read_error(exc: Exception) -> ValueError:
    if "xlrd" in str(exc).lower():
        return ValueError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。")
    return ValueError(f"无法读取Excel文件: {exc}")


def list_worksheets(path: str) -> List[str]:
    """Return the names of all worksheets of the workbook."""
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except Exception as exc:
        raise _read_error(exc)


def read_worksheet(path: str, sheet_name: str) -> pd.DataFrame:
    """Read one worksheet into a DataFrame."""
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except Exception as exc:
        raise _read_error(exc)


def worksheet_info(name: str, index: int, df: pd.DataFrame) -> Dict[str, Any]:
    """Worksheet attributes: name, index (1-based), rowCount, columnCount."""
    return {
        "name": name,
        "index": index,
        "rowCount": int(df.shape[0]),
        "columnCount": int(df.shape[1]),
    }


def preview_rows(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows of the data."""
    if not isinstance(n, int) or n < 1:
        raise ValueError("预览行数必须是正整数")
    return df.head(n)


def _make_unique(name: str, used: Set[str], limit: int) -> str:
    base = name[:limit]
    candidate = base
    counter = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        counter += 1
        suffix = f"_{counter}"
        candidate = base[:limit - len(suffix)] + suffix
        lowered = {u.lower() for u in used}
    used.add(candidate)
    return candidate


def legal_sheet_name(value: Any, used: Set[str]) -> str:
    """Convert a field value into a legal, unique Excel worksheet name."""
    name = _SHEET_INVALID_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not name:
        name = EMPTY_GROUP_NAME
    return _make_unique(name, used, MAX_SHEET_NAME_LENGTH)


def legal_file_stem(value: Any) -> str:
    """Convert a value into a file-system friendly name."""
    stem = _FILE_INVALID_CHARS.sub("_", str(value)).strip().strip(".")
    stem = re.sub(r"\s+", "_", stem)
    return stem[:MAX_FILE_STEM_LENGTH] or EMPTY_GROUP_NAME


def _group_label(key: Any) -> str:
    return EMPTY_GROUP_NAME if dp.is_blank_value(key) else str(key)


def _groups(df: pd.DataFrame, column: str):
    for key, group in df.groupby(column, sort=False, dropna=False):
        yield _group_label(key), group


def export_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1") -> str:
    """Write a DataFrame to an Excel file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=legal_sheet_name(sheet_name, set()), index=False)
    return path


def export_csv(df: pd.DataFrame, path: str, sep: str = ",", encoding: str = "utf-8-sig") -> str:
    """Write a DataFrame to a CSV file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, index=False, sep=sep, encoding=encoding)
    return path


def export_split_excel(df: pd.DataFrame, column: str, output_dir: str, base_name: str,
                       rule: Optional[FormattingRule] = None) -> List[str]:
    """Split the data by the values of a field; each value is exported to an independent
    Excel file whose worksheet is named after the legal value."""
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    os.makedirs(output_dir, exist_ok=True)
    used_files: Set[str] = set()
    paths: List[str] = []
    for label, group in _groups(df, column):
        part = group.copy()
        if rule is not None:
            part = dp.apply_formatting_rules(part, rule)
        sheet = legal_sheet_name(label, set())
        stem = _make_unique(f"{legal_file_stem(base_name)}_{legal_file_stem(label)}",
                            used_files, MAX_FILE_STEM_LENGTH)
        path = os.path.join(output_dir, f"{stem}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            part.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_csv(df: pd.DataFrame, column: str, output_dir: str, base_name: str,
                     sep: str = ",", encoding: str = "utf-8-sig") -> List[str]:
    """Split the data by the values of a field and export each part as a CSV file."""
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    os.makedirs(output_dir, exist_ok=True)
    used_files: Set[str] = set()
    paths: List[str] = []
    for label, group in _groups(df, column):
        stem = _make_unique(f"{legal_file_stem(base_name)}_{legal_file_stem(label)}",
                            used_files, MAX_FILE_STEM_LENGTH)
        path = os.path.join(output_dir, f"{stem}.csv")
        group.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths
