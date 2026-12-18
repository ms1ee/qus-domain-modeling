"""Excel 导入、工作表识别、元数据解析与数据预览。"""
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_SUFFIXES = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"


def list_worksheets(path):
    """返回工作簿中所有工作表名称（按原始顺序）。"""
    excel = pd.ExcelFile(path)
    try:
        return list(excel.sheet_names)
    finally:
        excel.close()


def load_worksheet(path, sheet_name):
    """读取单个工作表。"""
    return pd.read_excel(path, sheet_name=sheet_name)


def load_worksheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: load_worksheet(path, name) for name in sheet_names}


def _looks_like_date(series):
    sample = series.dropna().astype(str).str.strip().head(50)
    if sample.empty:
        return False
    if sample.str.fullmatch(r"\d+").any():
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return False
    return bool(parsed.notna().all())


def infer_field_type(series):
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if ptypes.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if ptypes.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if ptypes.is_numeric_dtype(series):
        return TYPE_NUMERIC
    if _looks_like_date(series):
        return TYPE_DATE
    return TYPE_CATEGORICAL


def build_field_metadata(df):
    """生成字段元数据表：字段名、位置、数据类型、缺失比例、唯一值数量。"""
    total = len(df)
    rows = []
    for position, column in enumerate(df.columns, start=1):
        series = df[column]
        missing_ratio = float(series.isna().sum()) / total if total else 0.0
        rows.append({
            "字段名": str(column),
            "位置": position,
            "数据类型": infer_field_type(series),
            "缺失比例": round(missing_ratio, 4),
            "唯一值数量": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "位置", "数据类型", "缺失比例", "唯一值数量"])


def sheet_summary(df):
    """返回工作表的行数与列数。"""
    return {"rowCount": int(len(df)), "columnCount": int(len(df.columns))}


def preview(df, n=5):
    """返回前 n 行数据。"""
    return df.head(n)
