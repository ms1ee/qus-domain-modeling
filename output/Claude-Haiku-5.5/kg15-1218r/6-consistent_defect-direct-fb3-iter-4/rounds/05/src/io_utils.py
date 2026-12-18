"""Excel 文件读取与数据元数据解析模块。"""
import os
import re

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_PATTERN = re.compile(r"^\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}")

TYPE_NUMERIC = "数值"
TYPE_TEXT = "文本"
TYPE_DATE = "日期"


def validate_file_path(path):
    """校验文件路径与扩展名，合法则返回路径。"""
    if not path or not os.path.isfile(path):
        raise ValueError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx / .xls 格式的文件。")
    return path


def list_sheet_names(path):
    """返回 Excel 文件中的所有工作表名称。"""
    with pd.ExcelFile(path) as xl:
        return list(xl.sheet_names)


def read_sheets(path, sheet_names):
    """读取指定的多个工作表，返回 {工作表名: DataFrame}。"""
    result = {}
    for name in sheet_names:
        result[name] = pd.read_excel(path, sheet_name=name)
    return result


def detect_field_type(series):
    """识别字段类型：数值 / 文本 / 日期。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if pd.api.types.is_bool_dtype(series):
        return TYPE_TEXT
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERIC
    non_null = series.dropna().astype(str)
    if non_null.empty:
        return TYPE_TEXT
    sample = non_null.head(50)
    if sample.map(lambda v: bool(DATE_PATTERN.match(v))).all():
        return TYPE_DATE
    return TYPE_TEXT


def build_metadata(df):
    """生成字段元数据表：字段名、数据类型、缺失数量、缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rate = (missing / total * 100) if total else 0.0
        rows.append({
            "字段": str(column),
            "类型": detect_field_type(series),
            "缺失数": missing,
            "缺失比例(%)": round(rate, 2),
        })
    return pd.DataFrame(rows, columns=["字段", "类型", "缺失数", "缺失比例(%)"])


def preview(df, n=10):
    """返回前 n 行数据预览。"""
    return df.head(n)
