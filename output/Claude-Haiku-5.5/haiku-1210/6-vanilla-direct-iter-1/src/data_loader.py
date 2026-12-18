"""Excel import, worksheet discovery, metadata parsing and data preview."""

import datetime
import os
import re
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
_DATE_PATTERN = re.compile(r"^\s*\d{4}\s*[-/.年]\s*\d{1,2}")


def validate_excel_path(path):
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path):
    """Return the list of worksheet names in an Excel file."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            names = list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError(f"读取该文件需要额外依赖（.xls 文件需要 xlrd）：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc
    if not names:
        raise ValueError("该文件中没有任何工作表。")
    return names


def load_sheets(path, sheet_names):
    """Read the given worksheets. Returns dict: sheet name -> DataFrame."""
    validate_excel_path(path)
    sheets = {}
    for name in sheet_names:
        sheets[name] = pd.read_excel(path, sheet_name=name)
    return sheets


def infer_column_type(series):
    """Return one of: 数值 (numerical), 分类 (categorical), 日期 (date)."""
    if is_bool_dtype(series):
        return "分类"
    if is_numeric_dtype(series):
        return "数值"
    if is_datetime64_any_dtype(series):
        return "日期"
    values = series.dropna()
    if values.empty:
        return "分类"
    sample = values.head(100)
    if all(isinstance(v, (datetime.date, datetime.datetime, pd.Timestamp)) for v in sample):
        return "日期"
    if all(isinstance(v, str) and _DATE_PATTERN.match(v) for v in sample):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().all():
            return "日期"
    return "分类"


def get_metadata(df):
    """Field-level metadata: name, type, non-null count, missing count and ratio."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": infer_column_type(series),
            "原始类型": str(series.dtype),
            "非空数量": total - missing,
            "缺失数量": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows)
