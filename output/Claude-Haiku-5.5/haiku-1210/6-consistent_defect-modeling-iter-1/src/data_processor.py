"""Data formatting operations and missing-value handling."""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

NUMBER_FORMAT_MODES = ("decimal", "percent", "scientific")
DATE_FORMAT_PATTERNS = {
    "date": "%Y-%m-%d",
    "datetime": "%Y-%m-%dT%H:%M:%S",
}
STRING_PROCESSING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")

_STRING_FUNCS = {
    "upper": lambda t: t.upper(),
    "lower": lambda t: t.lower(),
    "title": lambda t: t.title(),
    "trim": lambda t: t.strip(),
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "filter_special": lambda t: re.sub(r"[^\w\s\u4e00-\u9fff]", "", t),
}


@dataclass
class FormattingConfig:
    """Formatting settings and the ordered list of rules applied in this session.

    Each rule is a dict with a "kind" key:
      enum:   {"kind", "column", "mapping"}
      number: {"kind", "column", "decimal_places", "number_format"}
      date:   {"kind", "column", "date_format"}
      string: {"kind", "column", "mode"}
    """
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "date"
    string_processing_mode: str = "trim"
    rules: list[dict[str, Any]] = field(default_factory=list)


def is_numeric_column(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _check_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _check_numeric(df: pd.DataFrame, column: Any) -> None:
    _check_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法执行该操作。")


def handle_missing_values_fill(df: pd.DataFrame, column: str, method) -> pd.DataFrame:
    """Fill missing values of a numerical field.

    method: "mean", "median", "mode", or a custom numeric value (number or numeric string).
    Returns a new DataFrame with the filled column.
    """
    _check_numeric(df, column)
    result = df.copy()
    series = result[column]

    if isinstance(method, str):
        key = method.strip().lower()
        if key == "mean":
            fill_value = series.mean()
        elif key == "median":
            fill_value = series.median()
        elif key == "mode":
            modes = series.mode(dropna=True)
            if modes.empty:
                raise ValueError("该字段没有可用的众数。")
            fill_value = modes.iloc[0]
        else:
            try:
                fill_value = float(key)
            except ValueError as exc:
                raise ValueError("填充方法应为 mean、median、mode 或具体数值。") from exc
    elif isinstance(method, (int, float, np.number)) and not isinstance(method, bool):
        fill_value = method
    else:
        raise ValueError("填充方法应为 mean、median、mode 或具体数值。")

    if pd.isna(fill_value):
        raise ValueError("无法计算填充值（该字段可能全部为缺失值）。")
    result[column] = series.fillna(fill_value)
    return result


def delete_missing_rows(df: pd.DataFrame, columns: list[Any] | None = None) -> pd.DataFrame:
    """Delete records with missing values (in all fields, or only in the given fields)."""
    if columns:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def missing_record_stats(df: pd.DataFrame) -> dict[str, Any]:
    """Missing-value statistics on the record dimension only."""
    total = int(len(df))
    missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "missing_records": missing,
        "missing_proportion": (missing / total) if total else 0.0,
    }


def parse_mapping_text(text: str) -> dict[str, str]:
    """Parse interactive key=value mappings separated by commas."""
    mapping: dict[str, str] = {}
    for part in text.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射项 '{part}' 格式错误，应为 原值=新值。")
        key, value = part.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key == "":
            raise ValueError("映射的原值不能为空。")
        mapping[key] = value
    if not mapping:
        raise ValueError("未输入任何有效的映射关系。")
    return mapping


def _key_of(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def apply_enum_mapping(df: pd.DataFrame, column: Any, mapping: dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key=value mapping; unmatched values are kept."""
    _check_column(df, column)
    result = df.copy()

    def _map(value: Any) -> Any:
        if pd.isna(value):
            return value
        return mapping.get(_key_of(value), value)

    result[column] = result[column].map(_map)
    return result


def format_numeric(df: pd.DataFrame, column: Any, decimal_places: int = 2,
                   number_format: str = "decimal") -> pd.DataFrame:
    """Apply decimal rounding, percentage, or scientific notation to a numerical field."""
    _check_numeric(df, column)
    if number_format not in NUMBER_FORMAT_MODES:
        raise ValueError("数值格式无效，应为 decimal、percent 或 scientific。")
    if isinstance(decimal_places, bool) or not isinstance(decimal_places, int) \
            or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")

    result = df.copy()
    series = result[column]
    if number_format == "decimal":
        result[column] = series.round(decimal_places)
    else:
        def _fmt(value: Any) -> Any:
            if pd.isna(value):
                return None
            if number_format == "percent":
                return f"{value * 100:.{decimal_places}f}%"
            return f"{value:.{decimal_places}e}"

        result[column] = series.map(_fmt)
    return result


def standardize_dates(df: pd.DataFrame, column: Any, date_format: str = "date") -> pd.DataFrame:
    """Convert date values to ISO 8601. Unparseable values are kept unchanged."""
    _check_column(df, column)
    if date_format not in DATE_FORMAT_PATTERNS:
        raise ValueError("日期格式无效，应为 date（YYYY-MM-DD）或 datetime（YYYY-MM-DDTHH:MM:SS）。")
    if is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 为数值字段，无法标准化为日期。")

    result = df.copy()
    series = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    mask = parsed.notna()
    formatted = parsed.dt.strftime(DATE_FORMAT_PATTERNS[date_format])
    output = series.astype(object).copy()
    output[mask] = formatted[mask]
    result[column] = output
    return result


def _apply_text(series: pd.Series, func) -> pd.Series:
    output = series.astype(object).copy()
    mask = series.notna()
    output.loc[mask] = series.loc[mask].map(lambda value: func(str(value)))
    return output


def process_strings(df: pd.DataFrame, column: Any, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理模式无效。")
    result = df.copy()
    result[column] = _apply_text(result[column], _STRING_FUNCS[mode])
    return result


def apply_formatting_rules(df: pd.DataFrame, rules: list[dict[str, Any]]) -> pd.DataFrame:
    """Apply the configured formatting rules in order and return a new DataFrame."""
    result = df.copy()
    for rule in rules:
        column = rule.get("column")
        if column not in result.columns:
            continue
        kind = rule.get("kind")
        if kind == "enum":
            result = apply_enum_mapping(result, column, rule["mapping"])
        elif kind == "number":
            if is_numeric_column(result[column]):
                result = format_numeric(result, column, rule["decimal_places"], rule["number_format"])
        elif kind == "date":
            if not is_numeric_column(result[column]):
                result = standardize_dates(result, column, rule["date_format"])
        elif kind == "string":
            result = process_strings(result, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则类型：{kind}")
    return result
