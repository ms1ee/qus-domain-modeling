"""数据格式化、缺失值处理与异常值处理。"""
from __future__ import annotations

import re
import warnings

import pandas as pd

from src import analysis
from src.models import FormattingRule
from src.utils import to_text

FILL_METHODS = ("mean", "median", "mode")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
NUMBER_FORMATS = ("none", "percent", "scientific")
OUTLIER_METHODS = ("iqr", "zscore")


def _check_column(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    return df[column]


def _require_text(df: pd.DataFrame, column: str) -> pd.Series:
    series = _check_column(df, column)
    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        raise ValueError(f"字段“{column}”不是文本字段。")
    return series


# ---------------- 缺失值处理 ----------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """对数值字段的缺失值进行填充。

    method: "mean"（均值）、"median"（中位数）、"mode"（众数），
            或任意可转换为数字的字符串（自定义填充值）。
    返回填充后的新 DataFrame（不修改原数据）。
    """
    series = analysis.numeric_series(df, column)
    key = str(method).strip()
    lowered = key.lower()
    if lowered == "mean":
        fill = series.mean()
    elif lowered == "median":
        fill = series.median()
    elif lowered == "mode":
        modes = series.mode(dropna=True)
        fill = modes.iloc[0] if not modes.empty else None
    else:
        try:
            fill = float(key)
        except ValueError as exc:
            raise ValueError("填充方式无效：请使用 mean、median、mode 或具体数值。") from exc
    if fill is None or pd.isna(fill):
        raise ValueError(f"字段“{column}”没有可用于填充的非缺失值。")
    result = df.copy()
    result[column] = series.fillna(fill)
    return result


def delete_missing_records(df: pd.DataFrame) -> pd.DataFrame:
    """删除包含缺失值的记录。"""
    return df.dropna().reset_index(drop=True)


# ---------------- 枚举值替换 ----------------

def _map_value(value, mapping: dict):
    text = to_text(value)
    if text == "":
        return value
    return mapping.get(text, value)


def replace_enum_values(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """按 原值=新值 映射替换字段中的枚举值。"""
    series = _check_column(df, column)
    if not mapping:
        raise ValueError("映射关系不能为空。")
    result = df.copy()
    result[column] = series.map(lambda v: _map_value(v, mapping))
    return result


# ---------------- 数字格式化 ----------------

def format_numeric(df: pd.DataFrame, column: str, decimal_places: int | None = None,
                   number_format: str = "none") -> pd.DataFrame:
    """数值格式化：小数位数、百分比、科学计数法。"""
    series = analysis.numeric_series(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数字格式无效。")
    if decimal_places is not None and not 0 <= decimal_places <= 15:
        raise ValueError("小数位数应在 0 到 15 之间。")
    result = df.copy()
    if number_format == "none":
        if decimal_places is not None:
            result[column] = series.round(decimal_places)
        return result
    digits = 2 if decimal_places is None else decimal_places
    if number_format == "percent":
        result[column] = series.map(lambda v: f"{v * 100:.{digits}f}%" if pd.notna(v) else None)
    else:
        result[column] = series.map(lambda v: f"{v:.{digits}e}" if pd.notna(v) else None)
    return result


# ---------------- 日期标准化 ----------------

def standardize_dates(df: pd.DataFrame, column: str, with_time: bool = False) -> pd.DataFrame:
    """将日期字段统一为 ISO 8601 格式（YYYY-MM-DD 或 YYYY-MM-DDTHH:MM:SS）。"""
    series = _check_column(df, column)
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_datetime64_any_dtype(series):
        raise ValueError(f"字段“{column}”不是日期字段，无法标准化。")
    if pd.api.types.is_datetime64_any_dtype(series):
        parsed = series
    else:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(series, errors="coerce")
    unparsed = parsed.isna() & series.notna()
    if unparsed.any():
        raise ValueError(f"字段“{column}”中有 {int(unparsed.sum())} 个值无法识别为日期。")
    fmt = "%Y-%m-%dT%H:%M:%S" if with_time else "%Y-%m-%d"
    result = df.copy()
    result[column] = parsed.dt.strftime(fmt)
    return result


# ---------------- 字符串处理 ----------------

def _transform_text(value, mode: str):
    if not isinstance(value, str):
        return value
    if mode == "upper":
        return value.upper()
    if mode == "lower":
        return value.lower()
    if mode == "title":
        return value.title()
    if mode == "trim":
        return re.sub(r"\s+", " ", value.strip())
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", value)
    if mode == "filter_special":
        return re.sub(r"[^\w\s]|_", "", value)
    return value


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """文本字段处理：大小写转换、空格去除、特殊字符过滤。"""
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")
    series = _require_text(df, column)
    result = df.copy()
    result[column] = series.map(lambda v: _transform_text(v, mode))
    return result


# ---------------- 异常值处理 ----------------

def _outlier_mask(df: pd.DataFrame, column: str, method: str, threshold: float) -> pd.Series:
    analysis.numeric_series(df, column)
    if method == "iqr":
        return analysis.mark_outliers_iqr(df, column)
    if method == "zscore":
        return analysis.mark_outliers_zscore(df, column, threshold)
    raise ValueError("异常值检测方法无效。")


def mark_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                  threshold: float = 3.0) -> pd.DataFrame:
    """新增“<字段>_异常标记”列，标记异常值。"""
    mask = _outlier_mask(df, column, method, threshold)
    result = df.copy()
    result[f"{column}_异常标记"] = mask.values
    return result


def replace_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                     threshold: float = 3.0) -> pd.DataFrame:
    """将异常值替换为对应的边界值（IQR 边界或 Z-score 阈值边界）。"""
    series = analysis.numeric_series(df, column).astype(float)
    if method == "iqr":
        low, high = analysis.iqr_bounds(series)
    elif method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        low, high = analysis.zscore_bounds(series, threshold)
    else:
        raise ValueError("异常值检测方法无效。")
    result = df.copy()
    if pd.isna(low) or pd.isna(high):
        return result
    result[column] = series.clip(lower=low, upper=high)
    return result


def add_zscore_column(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """新增“<字段>_zscore”列，保存 Z-score 标准化结果。"""
    result = df.copy()
    result[f"{column}_zscore"] = analysis.zscore_series(df, column)
    return result


# ---------------- 格式化规则应用 ----------------

def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """对整张表应用格式化规则（数值格式、日期标准化、字符串处理、枚举映射）。"""
    result = df.copy()
    for col in list(result.columns):
        series = result[col]
        if pd.api.types.is_datetime64_any_dtype(series):
            if rule.date_format != "none":
                result = standardize_dates(result, col, with_time=(rule.date_format == "datetime"))
        elif analysis.is_numeric_column(series):
            if rule.decimal_places is not None or rule.number_format != "none":
                result = format_numeric(result, col, rule.decimal_places, rule.number_format)
        else:
            if rule.string_processing_mode != "none":
                result = process_strings(result, col, rule.string_processing_mode)
            if rule.enum_mapping:
                result = replace_enum_values(result, col, rule.enum_mapping)
    return result
