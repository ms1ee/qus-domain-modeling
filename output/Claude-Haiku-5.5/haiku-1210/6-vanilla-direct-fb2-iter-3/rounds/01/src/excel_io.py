"""Excel / CSV input-output helpers, metadata, splitting and export."""

from __future__ import annotations

import os
import re
from typing import Dict, List, Mapping, Sequence

import pandas as pd

from .analysis import TYPE_LABELS, infer_column_type

EXCEL_EXTENSIONS = (".xlsx", ".xls")
_INVALID_NAME_CHARS = re.compile(r'[\[\]:*?/\\<>|"]')
SHEET_NAME_MAX_LENGTH = 31
FILE_NAME_MAX_LENGTH = 100


def validate_excel_path(path: str) -> str:
    """Validate an Excel file path and return the cleaned path."""
    cleaned = path.strip().strip('"').strip("'")
    if not os.path.isfile(cleaned):
        raise FileNotFoundError(f"文件不存在: {cleaned}")
    if os.path.splitext(cleaned)[1].lower() not in EXCEL_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return cleaned


def list_sheets(path: str) -> List[str]:
    """Return the worksheet names of an Excel file."""
    path = validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库，当前环境不可用") from exc


def load_sheets(path: str, sheet_names: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """Load the given worksheets into a dict {sheet name: DataFrame}."""
    if not sheet_names:
        raise ValueError("未选择任何工作表")
    path = validate_excel_path(path)
    try:
        data = pd.read_excel(path, sheet_name=list(sheet_names))
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库，当前环境不可用") from exc
    return {name: data[name] for name in sheet_names}


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Metadata table: field name, data type, pandas dtype, missing count and rate."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append(
            {
                "字段名": str(col),
                "数据类型": TYPE_LABELS[infer_column_type(df[col])],
                "原始类型": str(df[col].dtype),
                "缺失数量": missing,
                "缺失比例": missing / total if total else 0.0,
            }
        )
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "原始类型", "缺失数量", "缺失比例"])


def preview_data(df: pd.DataFrame, rows: int = 10) -> pd.DataFrame:
    """First ``rows`` rows of the DataFrame."""
    if rows < 1:
        raise ValueError("预览行数必须为正整数")
    return df.head(rows)


def _safe_name(name: object, used: set, max_length: int) -> str:
    text = _INVALID_NAME_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:max_length]
    base = text
    candidate = base
    index = 1
    used_lower = {u.lower() for u in used}
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = base[: max_length - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def sanitize_sheet_name(name: object, used: set) -> str:
    """Convert a value into a legal, unique Excel sheet name."""
    return _safe_name(name, used, SHEET_NAME_MAX_LENGTH)


def export_excel(sheets: Mapping[str, pd.DataFrame], path: str) -> Dict[str, str]:
    """Write each DataFrame to its own worksheet.

    Returns a mapping {original key: final sheet name}.
    """
    if not sheets:
        raise ValueError("没有可导出的数据")
    if os.path.splitext(path)[1].lower() != ".xlsx":
        raise ValueError("Excel 导出文件必须以 .xlsx 结尾")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)

    used: set = set()
    mapping: Dict[str, str] = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, df in sheets.items():
            sheet_name = sanitize_sheet_name(key, used)
            df.to_excel(writer, sheet_name=sheet_name, index=False)
            mapping[str(key)] = sheet_name
    return mapping


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",", encoding: str = "utf-8-sig") -> str:
    """Export a DataFrame to a CSV file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def export_csv_batch(
    sheets: Mapping[str, pd.DataFrame],
    directory: str,
    delimiter: str = ",",
    encoding: str = "utf-8-sig",
) -> List[str]:
    """Export several DataFrames as separate CSV files inside ``directory``."""
    if not sheets:
        raise ValueError("没有可导出的数据")
    os.makedirs(directory, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for key, df in sheets.items():
        file_stem = _safe_name(key, used, FILE_NAME_MAX_LENGTH)
        file_path = os.path.join(directory, f"{file_stem}.csv")
        export_csv(df, file_path, delimiter, encoding)
        paths.append(file_path)
    return paths


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """Split a DataFrame by the distinct values of ``column`` (missing values excluded)."""
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    result: Dict[str, pd.DataFrame] = {}
    valid = df[df[column].notna()]
    for value, group in valid.groupby(column, sort=False):
        result[str(value)] = group.reset_index(drop=True)
    return result


def load_mapping_file(path: str) -> Dict[str, str]:
    """Load an enumeration mapping table (csv/xlsx). First column: original value,
    second column: new value. The first row is treated as a header."""
    cleaned = path.strip().strip('"').strip("'")
    if not os.path.isfile(cleaned):
        raise FileNotFoundError(f"映射表文件不存在: {cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext in (".csv", ".txt"):
        last_error = None
        df = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                df = pd.read_csv(cleaned, dtype=str, encoding=encoding, sep=None, engine="python")
                break
            except UnicodeDecodeError as exc:
                last_error = exc
        if df is None:
            raise ValueError(f"无法解析映射表编码: {last_error}")
    elif ext in EXCEL_EXTENSIONS:
        df = pd.read_excel(cleaned, dtype=str, sheet_name=0)
    else:
        raise ValueError("映射表仅支持 csv、txt、xlsx 或 xls 格式")

    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列（第一列原值，第二列新值）")
    mapping: Dict[str, str] = {}
    for old, new in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效数据")
    return mapping
