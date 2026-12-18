"""Excel 数据读取、字段类型识别与元数据解析。"""
from __future__ import annotations

import os
import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

from .analysis import is_categorical_column

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
FIELD_TYPE_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}


def validate_excel_path(path: str) -> str:
    """校验 Excel 文件路径，返回绝对路径。"""
    path = path.strip().strip('"').strip("'")
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_sheet_names(path: str) -> list:
    """返回 Excel 文件中的所有工作表名称。"""
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取 Excel 文件所需的依赖缺失（.xls 需要安装 xlrd）。") from exc


def read_sheets(path: str, sheet_names: list) -> dict:
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    result = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except ImportError as exc:
            raise RuntimeError("读取 Excel 文件所需的依赖缺失（.xls 需要安装 xlrd）。") from exc
    return result


def detect_field_type(series: pd.Series) -> str:
    """识别字段类型：numerical（数值）、date（日期）、text（文本）。"""
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    if ptypes.is_bool_dtype(series):
        return "text"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    values = series.dropna()
    if values.empty:
        return "text"
    sample = values.astype(str).head(50)
    if not all(re.search(r"[-/:]", v) for v in sample):
        return "text"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    return "date" if parsed.notna().all() else "text"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """解析数据元信息：字段名、数据类型、是否分类字段、缺失比例等。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": FIELD_TYPE_LABELS[detect_field_type(series)],
            "是否分类字段": "是" if is_categorical_column(series) else "否",
            "唯一值数": int(series.nunique(dropna=True)),
            "缺失数量": missing,
            "缺失比例": f"{(missing / total * 100 if total else 0.0):.2f}%",
        })
    return pd.DataFrame(rows)
