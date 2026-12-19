"""数据导入与元数据解析模块。"""

import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def check_excel_path(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def _open_excel(path):
    check_excel_path(path)
    try:
        return pd.ExcelFile(path)
    except ImportError as exc:
        raise ImportError(
            "读取 .xls 文件需要 xlrd 库（不在允许的依赖范围内），请另存为 .xlsx 格式后重试。"
        ) from exc


def list_sheets(path):
    """返回 Excel 文件中的所有工作表名称。"""
    with _open_excel(path) as xls:
        return list(xls.sheet_names)


def read_sheets(path, sheet_names=None):
    """读取指定工作表（默认全部），返回 {工作表名: DataFrame}。"""
    with _open_excel(path) as xls:
        available = list(xls.sheet_names)
        if sheet_names is None:
            sheet_names = available
        missing = [name for name in sheet_names if name not in available]
        if missing:
            raise ValueError(f"工作表不存在：{'、'.join(str(m) for m in missing)}")
        return {name: pd.read_excel(xls, sheet_name=name) for name in sheet_names}


def infer_column_type(series):
    """推断字段类型：numerical / categorical / date。"""
    if ptypes.is_bool_dtype(series):
        return "categorical"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(100)
    try:
        pd.to_numeric(sample, errors="raise")
        return "numerical"
    except (ValueError, TypeError):
        pass
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pd.to_datetime(sample, errors="raise")
        return "date"
    except (ValueError, TypeError, OverflowError):
        return "categorical"


def build_metadata(df):
    """生成元数据表：字段名、数据类型、非空数、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = missing / total * 100 if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例(%)": round(ratio, 2),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例(%)"])


def preview_data(df, n=5):
    """返回前 n 行数据。"""
    return df.head(n)
