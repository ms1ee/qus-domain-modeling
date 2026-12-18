"""Excel import, worksheet discovery, metadata parsing and preview."""

import datetime
import os

import pandas as pd

from analysis import is_numerical_column

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"
DATE_PATTERN = r"^\d{4}[-/.年]\d{1,2}([-/.月]\d{1,2})?"


def validate_excel_path(path):
    """Return a Chinese error message if the path is invalid, otherwise None."""
    if not path:
        return "文件路径不能为空，请重新输入。"
    if not os.path.isfile(path):
        return "文件不存在，请检查路径是否正确。"
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return "仅支持 .xlsx 或 .xls 格式的文件。"
    return None


def list_sheet_names(path):
    """Return the list of worksheet names in the workbook."""
    with pd.ExcelFile(path) as workbook:
        return list(workbook.sheet_names)


def read_worksheets(path, sheet_names):
    """Read the given worksheets; returns dict name -> DataFrame."""
    return {name: pd.read_excel(path, sheet_name=name) for name in sheet_names}


def infer_column_type(series):
    """Classify a column as 数值型 / 分类型 / 日期型."""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERIC
    values = series.dropna()
    if values.empty:
        return TYPE_CATEGORICAL
    if values.map(lambda v: isinstance(v, (datetime.date, pd.Timestamp))).all():
        return TYPE_DATE
    if is_numerical_column(values):
        return TYPE_NUMERIC
    texts = values.map(lambda v: str(v).strip()).head(200)
    if texts.str.match(DATE_PATTERN).mean() >= 0.9:
        return TYPE_DATE
    return TYPE_CATEGORICAL


def get_metadata(df):
    """Build a metadata table: field name, data type, missing counts and proportion."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": infer_column_type(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": f"{ratio * 100:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例"])


def preview(df, n=10):
    """Return the first n rows of the DataFrame."""
    return df.head(n)
