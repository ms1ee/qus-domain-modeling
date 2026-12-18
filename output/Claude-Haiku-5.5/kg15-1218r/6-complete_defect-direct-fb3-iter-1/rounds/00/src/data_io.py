"""数据导入与元数据解析模块。"""
from __future__ import annotations

import os
import warnings
from typing import Iterable

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

NUMERIC = "数值型"
CATEGORICAL = "分类型"
DATE = "日期型"


def validate_excel_path(path: str) -> None:
    """检查Excel文件路径是否有效。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")


def list_sheet_names(path: str) -> list[str]:
    """返回Excel文件中的所有工作表名称。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库") from exc
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def read_worksheets(path: str, sheet_names: Iterable[str]) -> dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    names = list(sheet_names)
    if not names:
        raise ValueError("未选择任何工作表")
    try:
        data = pd.read_excel(path, sheet_name=names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库") from exc
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return {name: data[name] for name in names}


def infer_column_type(series: pd.Series) -> str:
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if ptypes.is_bool_dtype(series):
        return CATEGORICAL
    if ptypes.is_numeric_dtype(series):
        return NUMERIC
    if ptypes.is_datetime64_any_dtype(series):
        return DATE

    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL

    try:
        numeric_ratio = pd.to_numeric(non_null, errors="coerce").notna().mean()
    except (TypeError, ValueError):
        numeric_ratio = 0.0
    if numeric_ratio >= 0.95:
        return NUMERIC

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
        date_ratio = parsed.notna().mean()
    except (TypeError, ValueError):
        date_ratio = 0.0
    if date_ratio >= 0.95:
        return DATE
    return CATEGORICAL


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成字段元数据：字段名、数据类型、缺失数量、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(series),
            "缺失数量": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows)


def preview_data(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """返回前 n 行数据用于预览。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
