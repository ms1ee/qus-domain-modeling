"""数据格式处理与内容清洗模块：缺失值处理、枚举替换、数值/日期/字符串格式化。"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass

import pandas as pd

ISO_DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_PROCESSING_MODES = ("upper", "lower", "title", "strip", "filter")
FILL_STATISTIC_METHODS = ("mean", "median", "mode")

_WHITESPACE_PATTERN = re.compile(r"\s+")
_SPECIAL_CHAR_PATTERN = re.compile(r"[^A-Za-z0-9\u4e00-\u9fff]")


@dataclass
class DataFormattingRule:
    decimal_places: int = 2
    percentage: bool = False
    scientific_notation: bool = False
    date_format: str = "date"
    string_processing_mode: str = "none"

    def validate(self) -> None:
        if self.decimal_places < 0:
            raise ValueError("小数位数不能为负数。")
        if self.date_format not in ISO_DATE_FORMATS:
            raise ValueError("日期格式无效，请选择 ISO 8601 格式（date 或 datetime）。")
        if self.string_processing_mode not in ("none",) + STRING_PROCESSING_MODES:
            raise ValueError("字符串处理模式无效。")


def is_numeric_column(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def is_date_like(series: pd.Series) -> bool:
    """判断字段是否为日期型（日期时间类型或大部分文本可解析为日期）。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        return False
    values = series.dropna().astype(str)
    if values.empty:
        return False
    if not values.str.contains(r"[-/.年]", regex=True).all():
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(values, errors="coerce")
    return bool(parsed.notna().mean() >= 0.9)


def is_text_column(series: pd.Series) -> bool:
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_numeric_dtype(series):
        return False
    if not (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)):
        return False
    return not is_date_like(series)


def missing_statistics(df: pd.DataFrame) -> dict:
    """按记录维度统计缺失情况（含至少一个缺失值的记录）。"""
    total = int(len(df))
    missing_records = int(df.isna().any(axis=1).sum()) if total else 0
    ratio = missing_records / total if total else 0.0
    return {
        "total_records": total,
        "missing_records": missing_records,
        "missing_ratio": float(ratio),
    }


def delete_missing_records(df: pd.DataFrame) -> pd.DataFrame:
    return df.dropna().reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """对数值字段填充缺失值。

    method 可为 "mean"（均值）、"median"（中位数）、"mode"（众数）或任意数值字符串（自定义值）。
    返回填充后的 DataFrame 副本。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if not is_numeric_column(series):
        raise ValueError(f"缺失值填充仅适用于数值字段，“{column}”不是数值字段。")

    result = df.copy()
    text = str(method).strip().lower()
    if text == "mean":
        value = series.mean()
    elif text == "median":
        value = series.median()
    elif text == "mode":
        modes = series.mode()
        if modes.empty:
            raise ValueError(f"字段“{column}”没有有效数据，无法计算众数。")
        value = modes.iloc[0]
    else:
        try:
            value = float(str(method).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError("填充方式无效：请输入 mean、median、mode 或数值型自定义值。") from exc

    if pd.isna(value):
        raise ValueError(f"字段“{column}”没有有效数据，无法计算填充值。")
    result[column] = series.fillna(value)
    return result


def replace_enum_values(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """按 key=value 映射替换枚举值（键与值均以字符串比较）。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if not mapping:
        raise ValueError("映射关系为空，无法替换。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v), v)
    )
    return result


def _transform_text(value: str, mode: str) -> str:
    if mode == "upper":
        return value.upper()
    if mode == "lower":
        return value.lower()
    if mode == "title":
        return value.title()
    if mode == "strip":
        return _WHITESPACE_PATTERN.sub("", value)
    if mode == "filter":
        return _SPECIAL_CHAR_PATTERN.sub("", value)
    return value


def process_strings(df: pd.DataFrame, columns, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    if mode not in STRING_PROCESSING_MODES:
        raise ValueError("字符串处理模式无效，可选：upper、lower、title、strip、filter。")
    result = df.copy()
    for column in columns:
        if column not in result.columns:
            raise KeyError(f"字段不存在：{column}")
        result[column] = result[column].map(
            lambda v: _transform_text(v, mode) if isinstance(v, str) else v
        )
    return result


def standardize_dates(df: pd.DataFrame, columns, date_format: str) -> pd.DataFrame:
    """将日期字段统一为 ISO 8601 格式（date 或 datetime）。无法解析的值保持原样。"""
    if date_format not in ISO_DATE_FORMATS:
        raise ValueError("日期格式无效，仅支持 ISO 8601 格式。")
    fmt = ISO_DATE_FORMATS[date_format]
    result = df.copy()
    for column in columns:
        if column not in result.columns:
            raise KeyError(f"字段不存在：{column}")
        original = result[column]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(original, errors="coerce")
        result[column] = [
            p.strftime(fmt) if pd.notna(p) else o for p, o in zip(parsed, original)
        ]
    return result


def format_numeric(df, columns, decimal_places=2, percentage=False, scientific_notation=False):
    """数值格式化：小数位数、百分比、科学计数法。"""
    if decimal_places < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    for column in columns:
        if column not in result.columns or not is_numeric_column(result[column]):
            continue
        if scientific_notation:
            result[column] = result[column].map(
                lambda v: v if pd.isna(v) else f"{float(v):.{decimal_places}e}"
            )
        elif percentage:
            result[column] = result[column].map(
                lambda v: v if pd.isna(v) else f"{float(v) * 100:.{decimal_places}f}%"
            )
        else:
            result[column] = result[column].round(decimal_places)
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: DataFormattingRule) -> pd.DataFrame:
    """按格式化规则依次处理日期、字符串与数值字段，返回新的 DataFrame。"""
    rule.validate()
    result = df.copy()
    date_columns = [c for c in result.columns if is_date_like(result[c])]
    if date_columns:
        result = standardize_dates(result, date_columns, rule.date_format)
    if rule.string_processing_mode != "none":
        text_columns = [
            c for c in result.columns if c not in date_columns and is_text_column(result[c])
        ]
        result = process_strings(result, text_columns, rule.string_processing_mode)
    numeric_columns = [c for c in result.columns if is_numeric_column(result[c])]
    result = format_numeric(
        result,
        numeric_columns,
        decimal_places=rule.decimal_places,
        percentage=rule.percentage,
        scientific_notation=rule.scientific_notation,
    )
    return result
