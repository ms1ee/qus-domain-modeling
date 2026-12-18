"""数据格式化与清洗处理函数：缺失值、枚举替换、数值/日期/字符串格式化。"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from typing import Dict, Optional, Optional as _Opt  # noqa: F401  (保留用于类型提示兼容)

import pandas as pd

from data_io import CATEGORICAL, DATE, NUMERICAL, infer_data_type, load_table

NUMBER_FORMATS = ("fixed", "percent", "scientific", "none")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special", "none")
FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill")


@dataclass
class FormattingRule:
    """格式化规则配置。"""

    enumReplacementEnabled: bool = False
    decimalPlaces: int = 2
    numberFormat: str = "none"
    dateFormat: str = "%Y-%m-%d"
    stringProcessingMode: str = "none"


def missing_value_statistics(df: pd.DataFrame) -> dict:
    """按字段与按记录统计缺失值。"""
    total = len(df)
    counts = df.isna().sum()
    count_values = counts.values.astype(int)
    if total:
        rates = count_values / total
    else:
        rates = [0.0] * len(count_values)
    by_field = pd.DataFrame(
        {
            "field": [str(c) for c in df.columns],
            "missing_count": count_values,
            "missing_rate": rates,
        }
    )
    record_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "by_field": by_field,
        "by_record": {
            "count": record_missing,
            "total": total,
            "rate": (record_missing / total) if total else 0.0,
        },
    }


def delete_missing_rows(df: pd.DataFrame, columns: Optional[list] = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为 None 时检查所有字段。"""
    return df.dropna(subset=columns).reset_index(drop=True)


def _coerce_constant(value: str, series: pd.Series):
    if pd.api.types.is_numeric_dtype(series):
        try:
            return float(value)
        except ValueError as exc:
            raise ValueError("数值字段的填充常量必须为数字。") from exc
    return value


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """填充指定字段的缺失值。

    method: "mean"、"median"、"mode"、"ffill"、"bfill"；
    其他任意字符串视为自定义常量。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if method is None or str(method) == "":
        raise ValueError("填充方式不能为空。")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError("均值与中位数填充仅适用于数值字段。")
        value = series.mean() if method == "mean" else series.median()
        if pd.isna(value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    else:
        value = _coerce_constant(str(method), series)
        result[column] = series.fillna(value)
    return result


def load_mapping_table(path: str) -> Dict[str, object]:
    """读取映射表：首列为原值，次列为替换值。"""
    table = load_table(path)
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值与替换值。")
    mapping: Dict[str, object] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = new
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, object]) -> pd.DataFrame:
    """按映射表替换枚举值，未命中的值保持不变。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


def format_numeric_column(
    df: pd.DataFrame, column: str, decimal_places: int, number_format: str
) -> pd.DataFrame:
    """数值格式化：固定小数位（fixed）、百分比（percent）或科学计数法（scientific）。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not 0 <= int(decimal_places) <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("不支持的数值格式。")
    result = df.copy()
    if number_format == "none":
        return result
    series = result[column]
    if not pd.api.types.is_numeric_dtype(series):
        raise ValueError("数值格式化仅适用于数值字段。")
    dp = int(decimal_places)
    if number_format == "fixed":
        result[column] = series.round(dp)
    elif number_format == "percent":
        result[column] = series.map(lambda v: f"{v * 100:.{dp}f}%" if pd.notna(v) else v)
    else:
        result[column] = series.map(lambda v: f"{v:.{dp}e}" if pd.notna(v) else v)
    return result


def _parse_dates(series: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(series, errors="coerce")


def standardize_dates(df: pd.DataFrame, column: str, date_format: str) -> pd.DataFrame:
    """将日期字段统一为指定格式；无法解析的原值保持不变。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    try:
        pd.Timestamp("2000-01-01").strftime(date_format)
    except ValueError as exc:
        raise ValueError("日期格式无效。") from exc
    result = df.copy()
    series = result[column]
    parsed = _parse_dates(series)
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), series)
    return result


def _transform_text(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return text.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^\w\s]", "", text)
    return text


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理方式。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: _transform_text(v, mode) if isinstance(v, str) else v
    )
    return result


def apply_formatting_rule(
    df: pd.DataFrame, rule: FormattingRule, mapping: Optional[Dict[str, object]] = None
) -> pd.DataFrame:
    """按格式化规则处理整个数据集（用于导出时统一应用）。"""
    result = df.copy()
    for column in list(result.columns):
        dtype = infer_data_type(result[column])
        if rule.enumReplacementEnabled and mapping and dtype == CATEGORICAL:
            result = replace_enum_values(result, column, mapping)
        if dtype == NUMERICAL and rule.numberFormat != "none":
            result = format_numeric_column(result, column, rule.decimalPlaces, rule.numberFormat)
        elif dtype == DATE:
            result = standardize_dates(result, column, rule.dateFormat)
        elif dtype == CATEGORICAL and rule.stringProcessingMode != "none":
            result = process_strings(result, column, rule.stringProcessingMode)
    return result
