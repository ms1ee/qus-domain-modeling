"""Excel import and data metadata parsing."""
from __future__ import annotations

import os
from typing import Dict, List

import pandas as pd

from analysis import TYPE_LABELS, infer_column_type

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path: str) -> str:
    """Validate an Excel file path and return its absolute form."""
    if not path or not path.strip():
        raise ValueError("文件路径不能为空")
    cleaned = os.path.expanduser(path.strip().strip('"'))
    absolute = os.path.abspath(cleaned)
    if not os.path.isfile(absolute):
        raise FileNotFoundError(f"文件不存在: {absolute}")
    if os.path.splitext(absolute)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return absolute


def list_sheet_names(path: str) -> List[str]:
    """Return the worksheet names contained in an Excel file."""
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise RuntimeError(
            "读取文件失败：缺少读取 .xls 所需的依赖，请将文件另存为 .xlsx 格式后重试"
        ) from exc
    except Exception as exc:  # corrupted or unsupported file
        raise ValueError(f"无法读取文件: {exc}") from exc


def load_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Load the selected worksheets into DataFrames."""
    result: Dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(path) as workbook:
            for name in sheet_names:
                result[name] = pd.read_excel(workbook, sheet_name=name)
    except ImportError as exc:
        raise RuntimeError(
            "读取文件失败：缺少读取 .xls 所需的依赖，请将文件另存为 .xlsx 格式后重试"
        ) from exc
    return result


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Metadata: field name, data type (numerical/categorical/date), missing ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "存储类型": str(series.dtype),
            "缺失数": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "存储类型", "缺失数", "缺失比例(%)"])
