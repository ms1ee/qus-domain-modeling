"""Excel 数据导入与元数据解析模块。"""
import datetime
import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

from analysis import to_numeric_if_possible

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_PARSE_THRESHOLD = 0.9


class ExcelImportError(Exception):
    """Excel 导入相关错误，消息为中文。"""


def validate_excel_path(file_path):
    """校验 Excel 文件路径。"""
    if not file_path or not str(file_path).strip():
        raise ExcelImportError("文件路径不能为空。")
    if not os.path.isfile(file_path):
        raise ExcelImportError(f"文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ExcelImportError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_worksheets(file_path):
    """返回 Excel 文件中所有工作表名称列表。"""
    validate_excel_path(file_path)
    try:
        with pd.ExcelFile(file_path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ExcelImportError("读取 .xls 文件需要 xlrd 库，请改用 .xlsx 文件。") from exc
    except Exception as exc:
        raise ExcelImportError(f"无法读取Excel文件：{exc}") from exc


def read_worksheet(file_path, sheet_name):
    """读取指定工作表为 DataFrame。"""
    validate_excel_path(file_path)
    try:
        return pd.read_excel(file_path, sheet_name=sheet_name)
    except ImportError as exc:
        raise ExcelImportError("读取 .xls 文件需要 xlrd 库，请改用 .xlsx 文件。") from exc
    except Exception as exc:
        raise ExcelImportError(f"读取工作表“{sheet_name}”失败：{exc}") from exc


def infer_data_type(series):
    """推断字段类型：numerical（数值型）、categorical（分类型）、date（日期型）。"""
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    if ptypes.is_bool_dtype(non_null):
        return "categorical"
    if ptypes.is_datetime64_any_dtype(non_null):
        return "date"
    if ptypes.is_numeric_dtype(non_null):
        return "numerical"
    if all(isinstance(v, (datetime.date, datetime.datetime, pd.Timestamp)) for v in non_null):
        return "date"
    if to_numeric_if_possible(series) is not None:
        return "numerical"
    if all(isinstance(v, str) for v in non_null):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                parsed = pd.to_datetime(non_null, errors="coerce")
            except (ValueError, TypeError, OverflowError):
                return "categorical"
        if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
            return "date"
    return "categorical"


def get_field_metadata(df):
    """解析字段元数据：字段名、数据类型、缺失比例。"""
    total = len(df)
    metadata = []
    for column in df.columns:
        series = df[column]
        ratio = (float(series.isna().sum()) / total) if total else 0.0
        metadata.append({
            "name": str(column),
            "dataType": infer_data_type(series),
            "missingRatio": ratio,
        })
    return metadata
