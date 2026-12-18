"""Excel 读取、元数据解析、数据预览与结果保存模块。"""
import datetime
import os
import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
_NUMERIC_LIKE = re.compile(r"\s*[-+]?\d+(\.\d+)?\s*")


class DataImportError(Exception):
    """数据导入与读写相关错误。"""


def validate_excel_path(path):
    """校验 Excel 文件路径。"""
    if not path or not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx / .xls 格式的文件")


def list_sheet_names(path):
    """返回工作簿中所有工作表名称。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError:
        raise DataImportError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 格式")
    except Exception as exc:
        raise DataImportError(f"无法解析Excel文件：{exc}")


def read_sheet(path, sheet_name):
    """读取单个工作表。"""
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError:
        raise DataImportError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 格式")
    except Exception as exc:
        raise DataImportError(f"读取工作表 '{sheet_name}' 失败：{exc}")


def read_sheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: read_sheet(path, name) for name in sheet_names}


def _is_date_like(series):
    """判断 object 类型字段是否为日期内容。"""
    non_null = series.dropna()
    if non_null.empty:
        return False
    sample = non_null.head(200)
    if all(isinstance(v, (datetime.date, datetime.datetime, pd.Timestamp)) for v in sample):
        return True
    if not all(isinstance(v, str) for v in sample):
        return False
    if sample.str.fullmatch(_NUMERIC_LIKE).any():
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    return bool(parsed.notna().mean() >= 0.9)


def detect_field_type(series):
    """识别字段类型：数值型 / 分类型 / 日期型。"""
    if ptypes.is_bool_dtype(series):
        return "分类型"
    if ptypes.is_numeric_dtype(series):
        return "数值型"
    if ptypes.is_datetime64_any_dtype(series):
        return "日期型"
    if _is_date_like(series):
        return "日期型"
    return "分类型"


def get_metadata(df):
    """生成字段元数据表：字段名、数据类型、缺失数量、缺失率。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": detect_field_type(df[col]),
            "缺失数量": missing,
            "缺失率": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失率"])


def preview_data(df, n=10):
    """返回前 n 行数据预览。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)


def save_table(df, path):
    """保存表格为 CSV 或 XLSX 文件。"""
    ext = os.path.splitext(path)[1].lower()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    elif ext == ".xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        raise DataImportError("结果文件仅支持 .csv 或 .xlsx 格式")
    return path
