"""数据导入与元信息解析模块。"""
from __future__ import annotations

import os
import warnings
from typing import Dict, List

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path: str) -> str:
    """校验 Excel 文件路径，返回规范化后的绝对路径。"""
    path = path.strip().strip('"').strip("'")
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def _engine_for(path: str) -> str:
    return "xlrd" if path.lower().endswith(".xls") else "openpyxl"


def list_sheet_names(path: str) -> List[str]:
    """自动识别工作表数量与名称。"""
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要 xlrd 库（不在允许的依赖列表中），请改用 .xlsx 文件。") from exc
    if not names:
        raise ValueError("该 Excel 文件中没有任何工作表。")
    return names


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表。"""
    engine = _engine_for(path)
    result: Dict[str, pd.DataFrame] = {}
    try:
        for name in sheet_names:
            result[name] = pd.read_excel(path, sheet_name=name, engine=engine)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要 xlrd 库（不在允许的依赖列表中），请改用 .xlsx 文件。") from exc
    return result


def infer_column_type(series: pd.Series) -> str:
    """推断字段类型：数值 / 分类 / 日期。"""
    if ptypes.is_bool_dtype(series):
        return "分类"
    if ptypes.is_numeric_dtype(series):
        return "数值"
    if ptypes.is_datetime64_any_dtype(series):
        return "日期"
    non_null = series.dropna()
    if non_null.empty:
        return "分类"
    sample = non_null.astype(str).head(200)
    # 纯数字字符串视为数值/编码，不判定为日期
    if sample.str.fullmatch(r"\s*-?\d+(\.\d+)?\s*").all():
        return "分类"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "日期"
    return "分类"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """解析字段名、数据类型与缺失值比例。"""
    rows = []
    for col in df.columns:
        s = df[col]
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(s),
            "存储类型": str(s.dtype),
            "缺失数": int(s.isna().sum()),
            "缺失比例": f"{s.isna().mean():.2%}",
        })
    return pd.DataFrame(rows)


def preview_data(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """返回前 N 行数据用于预览。"""
    return df.head(n)
