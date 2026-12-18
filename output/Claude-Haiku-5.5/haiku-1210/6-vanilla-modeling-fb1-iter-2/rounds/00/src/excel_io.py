"""Excel import, worksheet discovery, metadata parsing and preview."""

import os
from typing import Any, Dict, List

import pandas as pd

from src.analysis import is_numeric_series
from src.data_processor import parse_dates

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def validate_excel_path(path: str) -> None:
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheets(path: str) -> List[str]:
    """Return the worksheet names of an Excel file."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ValueError("读取该文件缺少必要的解析库（.xls 格式需要 xlrd 库）。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc


def read_sheet(path: str, sheet_name: str) -> pd.DataFrame:
    validate_excel_path(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise ValueError("读取该文件缺少必要的解析库（.xls 格式需要 xlrd 库）。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表 {sheet_name} 失败：{exc}") from exc


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    return {name: read_sheet(path, name) for name in sheet_names}


def infer_data_type(series: pd.Series) -> str:
    """Return 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if is_numeric_series(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    values = series.dropna()
    if values.empty:
        return "categorical"
    numeric_ratio = pd.to_numeric(values, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return "numerical"
    date_ratio = parse_dates(values.astype(str)).notna().mean()
    if date_ratio >= 0.95:
        return "date"
    return "categorical"


def get_metadata(df: pd.DataFrame) -> List[Dict[str, Any]]:
    total = len(df)
    result = []
    for col in df.columns:
        missing_rate = float(df[col].isna().sum()) / total if total else 0.0
        result.append({
            "name": str(col),
            "dataType": infer_data_type(df[col]),
            "missingRate": missing_rate,
        })
    return result


def preview(df: pd.DataFrame, rows: int = 10) -> pd.DataFrame:
    if rows < 1:
        raise ValueError("预览行数必须大于 0。")
    return df.head(rows)
