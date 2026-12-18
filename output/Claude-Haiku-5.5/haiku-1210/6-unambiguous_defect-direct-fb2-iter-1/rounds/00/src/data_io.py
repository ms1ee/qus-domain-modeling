"""数据导入、元数据解析与数据预览模块。"""
from __future__ import annotations

import os
import warnings
from typing import Dict, List, Sequence

import pandas as pd
from pandas.api import types as ptypes

NUMERIC_TYPE = "数值型"
CATEGORICAL_TYPE = "分类型"
DATE_TYPE = "日期型"
SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def check_excel_path(path: str) -> str:
    """校验Excel文件路径，返回绝对路径；不合法时抛出带中文提示的 ValueError。"""
    if not path or not path.strip():
        raise ValueError("文件路径不能为空。")
    abs_path = os.path.abspath(os.path.expanduser(path.strip()))
    if not os.path.isfile(abs_path):
        raise ValueError(f"文件不存在：{abs_path}")
    if os.path.splitext(abs_path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return abs_path


def list_sheet_names(path: str) -> List[str]:
    """识别Excel文件中的全部工作表名称。"""
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise ValueError("读取该Excel文件缺少依赖库（.xls 需要 xlrd 库），请安装后重试。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def read_sheets(path: str, sheet_names: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """批量读取指定工作表，返回 {工作表名: DataFrame}。"""
    result: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except Exception as exc:
            raise ValueError(f"读取工作表「{name}」失败：{exc}") from exc
    return result


def is_numeric_series(series: pd.Series) -> bool:
    """判断是否为数值型（排除布尔型）。"""
    return bool(ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series))


def infer_column_type(series: pd.Series) -> str:
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if ptypes.is_bool_dtype(series):
        return CATEGORICAL_TYPE
    if ptypes.is_datetime64_any_dtype(series):
        return DATE_TYPE
    if ptypes.is_numeric_dtype(series):
        return NUMERIC_TYPE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL_TYPE
    sample = non_null.astype(str).str.strip().head(200)
    if sample.str.fullmatch(r"\d+").all():
        return CATEGORICAL_TYPE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return CATEGORICAL_TYPE
    if parsed.notna().mean() >= 0.9:
        return DATE_TYPE
    return CATEGORICAL_TYPE


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """解析数据元信息：字段名、数据类型、非空数、缺失数与缺失比例。"""
    rows = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": infer_column_type(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例"])


def preview_data(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """返回前 n 行数据用于预览。"""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
