"""Excel import, worksheet listing, metadata parsing and mapping-file loading."""
from __future__ import annotations

import os
from typing import Dict, Sequence

import pandas as pd

from src.analysis import infer_column_type

EXCEL_EXTENSIONS = (".xlsx", ".xls")
MAPPING_EXTENSIONS = (".xlsx", ".xls", ".csv")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def _clean_path(path: str) -> str:
    return path.strip().strip('"').strip("'")


def validate_excel_path(path: str) -> str:
    """Check that the path points to an existing .xlsx/.xls file; return absolute path."""
    path = _clean_path(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    if os.path.splitext(path)[1].lower() not in EXCEL_EXTENSIONS:
        raise ValueError("仅支持 .xlsx / .xls 格式的文件")
    return os.path.abspath(path)


def validate_mapping_path(path: str) -> str:
    """Check that the path points to an existing mapping file (.xlsx/.xls/.csv)."""
    path = _clean_path(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在: {path}")
    if os.path.splitext(path)[1].lower() not in MAPPING_EXTENSIONS:
        raise ValueError("映射表仅支持 .xlsx / .xls / .csv 格式")
    return os.path.abspath(path)


def _engine_error(path: str, exc: Exception) -> RuntimeError:
    if os.path.splitext(path)[1].lower() == ".xls":
        return RuntimeError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 后重试。")
    return RuntimeError(f"读取 Excel 文件失败: {exc}")


def list_worksheets(path: str) -> list:
    """Return all worksheet names of an Excel file."""
    try:
        xls = pd.ExcelFile(path)
    except ImportError as exc:
        raise _engine_error(path, exc) from exc
    try:
        return list(xls.sheet_names)
    finally:
        xls.close()


def read_worksheets(path: str, sheets: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """Read the selected worksheets. Column names are converted to strings."""
    if not sheets:
        raise ValueError("未选择任何工作表")
    try:
        data = pd.read_excel(path, sheet_name=list(sheets))
    except ImportError as exc:
        raise _engine_error(path, exc) from exc
    result = {}
    for name in sheets:
        df = data[name]
        df.columns = [str(c) for c in df.columns]
        result[name] = df
    return result


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Field metadata: name, data type (numerical/categorical/date), missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "field": str(col),
            "data_type": TYPE_LABELS[infer_column_type(df[col])],
            "missing_count": missing,
            "missing_ratio": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["field", "data_type", "missing_count", "missing_ratio"])


def preview(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows."""
    return df.head(n)


def load_mapping_file(path: str) -> Dict[str, str]:
    """Load an enumerated-value mapping table: first column = original value, second = new value."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in EXCEL_EXTENSIONS:
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .xlsx / .xls / .csv 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值")
    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目")
    return mapping


def save_dataframe(df: pd.DataFrame, path: str) -> None:
    """Save a DataFrame to an .xlsx file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_excel(path, index=False, engine="openpyxl")


def read_dataframe(path: str) -> pd.DataFrame:
    """Read a DataFrame saved by save_dataframe."""
    return pd.read_excel(path)
