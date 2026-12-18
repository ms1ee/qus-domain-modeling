"""Excel import, metadata parsing and data preview helpers."""

import datetime as dt
import os
import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

from analysis import is_categorical_field

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
META_COLUMNS = ["字段名", "数据类型", "是否分类字段", "缺失比例"]
_DATE_STRING_PATTERN = re.compile(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}([ T]\d{1,2}:\d{2}(:\d{2})?)?$")


class DataImportError(Exception):
    """Raised when an Excel file cannot be imported."""


def validate_file_path(path):
    """Validate that path points to an existing .xlsx or .xls file."""
    if not path:
        raise DataImportError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在，请检查路径：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    return path


def list_sheet_names(path):
    """Return the worksheet names of an Excel workbook."""
    validate_file_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise DataImportError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取Excel文件：{exc}") from exc


def read_sheet(path, sheet_name):
    """Read one worksheet into a DataFrame."""
    validate_file_path(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise DataImportError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise DataImportError(f"读取工作表 {sheet_name} 失败：{exc}") from exc


def infer_field_type(series):
    """Classify a field as 数值型, 日期型 or 文本型."""
    if ptypes.is_bool_dtype(series):
        return "文本型"
    if ptypes.is_numeric_dtype(series):
        return "数值型"
    if ptypes.is_datetime64_any_dtype(series):
        return "日期型"
    values = series.dropna()
    if values.empty:
        return "文本型"
    if all(isinstance(v, (dt.datetime, dt.date)) for v in values):
        return "日期型"
    if all(isinstance(v, str) and _DATE_STRING_PATTERN.match(v.strip()) for v in values):
        return "日期型"
    return "文本型"


def get_metadata(df):
    """Return metadata rows: field name, data type, categorical flag, missing ratio.

    Text fields are never treated as categorical fields.
    """
    rows = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        field_type = infer_field_type(series)
        categorical = field_type == "数值型" and is_categorical_field(series)
        missing_ratio = float(series.isna().sum() / total) if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": field_type,
            "是否分类字段": "是" if categorical else "否",
            "缺失比例": missing_ratio,
        })
    return rows
