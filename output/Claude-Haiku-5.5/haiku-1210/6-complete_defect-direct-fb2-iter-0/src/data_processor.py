"""数据格式操作与缺失值处理模块。"""
from __future__ import annotations

import os
import re
import warnings
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from pandas.api import types as ptypes

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    if ptypes.is_bool_dtype(df[column]) or not ptypes.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值类型。")


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """使用指定方式填充某字段的缺失值，返回新的 DataFrame。

    method 取值：mean（均值）、median（中位数）、mode（众数）、
    zero（填0）、ffill（前向填充）、bfill（后向填充）。
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    result = df.copy()
    s = result[column]
    if method in ("mean", "median"):
        _require_numeric(result, column)
        value = s.mean() if method == "mean" else s.median()
        result[column] = s.fillna(value)
    elif method == "mode":
        modes = s.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有可用的众数。")
        result[column] = s.fillna(modes.iloc[0])
    elif method == "zero":
        _require_numeric(result, column)
        result[column] = s.fillna(0)
    elif method == "ffill":
        result[column] = s.ffill()
    elif method == "bfill":
        result[column] = s.bfill()
    return result


def drop_missing_rows(df: pd.DataFrame, columns: Optional[List[Any]] = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为空时针对所有字段。"""
    if columns:
        for c in columns:
            _check_column(df, c)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """返回 (字段维度缺失统计, 记录维度缺失统计)。"""
    total = len(df)
    field_rows = []
    for col in df.columns:
        n = int(df[col].isna().sum())
        field_rows.append({
            "字段名": str(col),
            "缺失数量": n,
            "缺失比例": f"{(n / total):.2%}" if total else "0.00%",
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数量", "缺失比例"])

    per_row = df.isna().sum(axis=1)
    counts = per_row.value_counts().sort_index()
    record_df = pd.DataFrame({
        "缺失字段数": counts.index.astype(int),
        "记录数": counts.values.astype(int),
    })
    record_df["记录比例"] = (record_df["记录数"] / total).map(lambda x: f"{x:.2%}") if total else "0.00%"
    return field_df, record_df


# ---------------------------------------------------------------- 格式处理

def _lookup(value: Any, mapping: Dict[str, Any]) -> Any:
    if pd.isna(value):
        return value
    candidates = [value, str(value).strip()]
    if isinstance(value, float) and value.is_integer():
        candidates.append(str(int(value)))
    for key in candidates:
        try:
            if key in mapping:
                return mapping[key]
        except TypeError:
            continue
    return value


def enum_replace(df: pd.DataFrame, column: str, mapping: Dict[str, Any]) -> pd.DataFrame:
    """按映射表替换枚举值。"""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].map(lambda v: _lookup(v, mapping))
    return result


def load_mapping_file(path: str) -> Dict[str, Any]:
    """读取映射表（第一列原值，第二列新值），支持 .xlsx/.xls/.csv。"""
    path = path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    if path.lower().endswith(".csv"):
        df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif path.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping: Dict[str, Any] = {}
    for old, new in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if pd.isna(old) or pd.isna(new):
            continue
        mapping[str(old).strip()] = new
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2, mode: str = "decimal") -> pd.DataFrame:
    """数值格式化：decimal（保留小数位，保持数值）、percent（百分比文本）、scientific（科学计数法文本）。"""
    _check_column(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not 0 <= decimals <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    _require_numeric(df, column)
    result = df.copy()
    s = result[column]
    if mode == "decimal":
        result[column] = s.round(decimals)
    elif mode == "percent":
        result[column] = s.map(lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else x)
    else:
        result[column] = s.map(lambda x: f"{x:.{decimals}e}" if pd.notna(x) else x)
    return result


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：无法解析的原值保持不变。"""
    _check_column(df, column)
    s = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(s, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), s)
    return result


def _transform_text(value: Any, mode: str) -> Any:
    if not isinstance(value, str):
        return value
    if mode == "upper":
        return value.upper()
    if mode == "lower":
        return value.lower()
    if mode == "title":
        return value.title()
    if mode == "trim":
        return re.sub(r"\s+", " ", value).strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", value)
    if mode == "remove_special":
        return re.sub(r"[^\w\u4e00-\u9fff]", "", value)
    return value


def string_process(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    result = df.copy()
    result[column] = result[column].map(lambda v: _transform_text(v, mode))
    return result


def apply_formatting(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """按格式规则配置批量应用格式化操作。

    config 可包含：mapping_column、mapping、number_columns、decimals、number_mode、
    date_columns、date_format、string_columns、string_mode。
    """
    result = df.copy()
    map_col = config.get("mapping_column")
    mapping = config.get("mapping")
    if map_col and mapping and map_col in result.columns:
        result = enum_replace(result, map_col, mapping)
    for col in config.get("number_columns", []) or []:
        if col in result.columns and ptypes.is_numeric_dtype(result[col]) \
                and not ptypes.is_bool_dtype(result[col]):
            result = format_numeric(result, col,
                                    decimals=config.get("decimals", 2),
                                    mode=config.get("number_mode", "decimal"))
    for col in config.get("date_columns", []) or []:
        if col in result.columns:
            result = standardize_dates(result, col, config.get("date_format", "%Y-%m-%d"))
    for col in config.get("string_columns", []) or []:
        if col in result.columns:
            result = string_process(result, col, config.get("string_mode", "trim"))
    return result
