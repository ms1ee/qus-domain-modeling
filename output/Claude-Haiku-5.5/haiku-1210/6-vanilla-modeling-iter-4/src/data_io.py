"""Excel import, metadata parsing and data preview."""
from __future__ import annotations

import os
import warnings
from typing import Dict, List

import pandas as pd

from utils import is_numeric_series

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATA_TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class Workbook:
    """Represents an imported Excel workbook (file-level information)."""

    def __init__(self, file_path: str, file_format: str, sheet_names: List[str]) -> None:
        self.file_path = file_path
        self.format = file_format
        self.sheet_names = sheet_names

    @property
    def sheet_count(self) -> int:
        return len(self.sheet_names)


def open_workbook(file_path: str) -> Workbook:
    file_path = file_path.strip()
    if not os.path.isfile(file_path):
        raise ValueError(f"文件不存在: {file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(file_path) as xls:
            names = [str(n) for n in xls.sheet_names]
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取文件: {exc}") from exc
    if not names:
        raise ValueError("该文件中没有工作表。")
    return Workbook(os.path.abspath(file_path), ext[1:], names)


def read_sheet(file_path: str, sheet_name: str) -> pd.DataFrame:
    try:
        return pd.read_excel(file_path, sheet_name=sheet_name)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表 {sheet_name} 失败: {exc}") from exc


def read_sheets(file_path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    return {name: read_sheet(file_path, name) for name in sheet_names}


def infer_data_type(series: pd.Series) -> str:
    """Return 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(200).astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            pd.to_numeric(sample, errors="raise")
            return "numerical"
        except (ValueError, TypeError):
            pass
        if sample.str.contains(r"\d").all():
            try:
                pd.to_datetime(sample, errors="raise")
                return "date"
            except (ValueError, TypeError, OverflowError):
                pass
    return "categorical"


def describe_fields(df: pd.DataFrame) -> pd.DataFrame:
    """Field metadata: name, data type label, missing ratio (0-1)."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = float(series.isna().sum()) / total if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": DATA_TYPE_LABELS[infer_data_type(series)],
            "缺失比例": missing,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例"])


def preview_frame(df: pd.DataFrame, rows: int) -> pd.DataFrame:
    if rows < 1:
        raise ValueError("预览行数必须大于 0。")
    return df.head(rows)
