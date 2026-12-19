"""Excel import, metadata parsing and preview."""

import os
from typing import Dict, List

import pandas as pd

from src.analysis import detect_field_type
from src.validators import ValidationError

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def check_excel_path(path: str) -> str:
    """Validate an Excel file path and return its absolute path."""
    cleaned = (path or "").strip().strip('"')
    if not cleaned:
        raise ValidationError("文件路径不能为空。")
    if not os.path.isfile(cleaned):
        raise ValidationError("文件不存在，请检查路径后重新输入。")
    if os.path.splitext(cleaned)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValidationError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(cleaned)


def open_excel(path: str) -> pd.ExcelFile:
    try:
        return pd.ExcelFile(path)
    except ImportError as exc:
        raise ValidationError("读取 .xls 文件需要安装 xlrd 库，请改用 .xlsx 文件。") from exc
    except Exception as exc:  # pandas raises many engine-specific exceptions
        raise ValidationError(f"无法读取该 Excel 文件: {exc}") from exc


def list_worksheets(path: str) -> List[str]:
    """Return the worksheet names of an Excel file."""
    xf = open_excel(path)
    try:
        return list(xf.sheet_names)
    finally:
        xf.close()


def read_worksheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets into DataFrames keyed by sheet name."""
    xf = open_excel(path)
    try:
        result = {}
        for name in sheet_names:
            result[name] = xf.parse(sheet_name=name)
        return result
    finally:
        xf.close()


def build_metadata(df: pd.DataFrame) -> List[dict]:
    """Field name, data type and missing value ratio for each field."""
    total = len(df)
    rows = []
    for col in df.columns:
        ratio = float(df[col].isna().mean()) if total else 0.0
        rows.append({
            "name": str(col),
            "data_type": detect_field_type(df[col]),
            "missing_ratio": ratio,
        })
    return rows


def preview(df: pd.DataFrame, n: int) -> pd.DataFrame:
    return df.head(n)
