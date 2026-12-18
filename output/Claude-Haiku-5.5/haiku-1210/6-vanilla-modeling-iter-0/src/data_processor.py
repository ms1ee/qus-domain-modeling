"""Data cleaning and formatting: missing values, outliers, enum mapping, number/date/string formatting."""

import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from analysis import iqr_bounds, zscore_values
from utils import is_numeric_series

NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_MODES = ("mark", "replace_median", "cap", "remove")
ISO_DATE_FORMAT = "%Y-%m-%d"


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "iso"
    string_processing_mode: str = "none"
    number_fields: List[str] = field(default_factory=list)
    date_fields: List[str] = field(default_factory=list)
    string_fields: List[str] = field(default_factory=list)
    mapping_field: Optional[str] = None
    mapping_entries: Dict[str, str] = field(default_factory=dict)
    mapping_file_path: Optional[str] = None


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of `column`.

    method: 'mean', 'median', 'mode' or 'custom:<value>'.
    Returns a new DataFrame with the filled column.
    """
    _check_column(df, column)
    text = str(method).strip()
    lowered = text.lower()
    series = df[column]
    if lowered in ("mean", "median"):
        numeric = _to_numeric(series)
        if numeric.notna().sum() == 0:
            raise ValueError(f"字段 '{column}' 不是数值字段，无法使用该填充方式。")
        fill_value = float(numeric.mean()) if lowered == "mean" else float(numeric.median())
    elif lowered == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段全部为缺失值，无法计算众数。")
        fill_value = modes.iloc[0]
    elif lowered.startswith("custom:"):
        raw = text[len("custom:"):]
        if raw == "":
            raise ValueError("自定义填充值不能为空。")
        fill_value = raw
        if is_numeric_series(series):
            try:
                fill_value = float(raw)
            except ValueError as exc:
                raise ValueError("该数值字段的自定义填充值必须为数字。") from exc
    else:
        raise ValueError(f"不支持的填充方式：{method}。")
    result = df.copy()
    result[column] = series.fillna(fill_value)
    return result


def delete_missing_rows(df: pd.DataFrame, columns: Optional[List[str]] = None) -> pd.DataFrame:
    """Delete records with missing values in the given columns (all columns when None)."""
    if columns:
        for column in columns:
            _check_column(df, column)
        return df.dropna(subset=list(columns)).copy()
    return df.dropna().copy()


def replace_by_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Enumerated value replacement using a key-value mapping table."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_map)
    return result


def load_mapping_table(file_path: str) -> Dict[str, str]:
    """Load a two-column mapping table (original value, new value) from CSV or Excel."""
    if not os.path.isfile(file_path):
        raise ValueError("映射表文件不存在。")
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == ".csv":
            df = pd.read_csv(file_path, dtype=str, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            df = pd.read_excel(file_path, dtype=str)
        else:
            raise ValueError("映射表仅支持 CSV 或 Excel 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射表失败：{exc}") from exc
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值。")
    mapping: Dict[str, str] = {}
    for key, value in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表没有有效的映射记录。")
    return mapping


def format_numbers(df: pd.DataFrame, column: str, decimal_places: int, number_format: str) -> pd.DataFrame:
    """Numerical formatting: decimal (rounded number), percent or scientific notation."""
    _check_column(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式无效，应为 decimal、percent 或 scientific。")
    if decimal_places < 0 or decimal_places > 15:
        raise ValueError("小数位数应在 0 到 15 之间。")
    series = df[column]
    numeric = _to_numeric(series)
    if number_format == "decimal":
        formatted = numeric.round(decimal_places)
    elif number_format == "percent":
        formatted = numeric.map(
            lambda x: f"{x * 100:.{decimal_places}f}%" if pd.notna(x) else None
        )
    else:
        formatted = numeric.map(
            lambda x: f"{x:.{decimal_places}e}" if pd.notna(x) else None
        )
    result = df.copy()
    result[column] = formatted.where(numeric.notna() | series.isna(), series)
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str) -> pd.DataFrame:
    """Date standardization. date_format 'iso' gives ISO 8601 (YYYY-MM-DD); otherwise a strftime pattern."""
    _check_column(df, column)
    pattern = ISO_DATE_FORMAT if str(date_format).strip().lower() in ("iso", "iso8601") else str(date_format).strip()
    if not pattern:
        raise ValueError("日期格式不能为空。")
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(pattern)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal and special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")

    def _transform(value):
        if pd.isna(value):
            return value
        text = str(value)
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
        return re.sub(r"[^\w\s]", "", text).strip()

    result = df.copy()
    result[column] = result[column].map(_transform)
    return result


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Z-score normalization. Adds '<column>_zscore' and '<column>_is_outlier' (|z| > threshold)."""
    _check_column(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须为正数。")
    numeric = _to_numeric(df[column])
    z = zscore_values(numeric)
    result = df.copy()
    result[f"{column}_zscore"] = z.round(6)
    result[f"{column}_is_outlier"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result


def handle_outliers(df: pd.DataFrame, column: str, method: str, mode: str,
                    threshold: Optional[float] = None) -> pd.DataFrame:
    """Outlier detection and handling.

    method: 'iqr' or 'zscore' (zscore requires threshold).
    mode: 'mark' (add flag column), 'replace_median', 'cap' (IQR only, clip to fences), 'remove'.
    """
    _check_column(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法无效，应为 iqr 或 zscore。")
    if mode not in OUTLIER_MODES:
        raise ValueError("异常值处理方式无效。")
    if mode == "cap" and method != "iqr":
        raise ValueError("截断处理仅适用于 IQR 检测方法。")
    numeric = _to_numeric(df[column])
    valid = numeric.dropna()
    if valid.empty:
        raise ValueError(f"字段 '{column}' 没有可用的数值数据。")
    if method == "iqr":
        lower, upper = iqr_bounds(valid)
        mask = (numeric < lower) | (numeric > upper)
    else:
        if threshold is None or threshold <= 0:
            raise ValueError("Z-score阈值必须为正数。")
        mask = zscore_values(numeric).abs() > threshold
    mask = mask.fillna(False).astype(bool)

    result = df.copy()
    if mode == "mark":
        result[f"{column}_is_outlier"] = mask
        return result
    if mode == "remove":
        return result.loc[~mask].copy()
    if mode == "replace_median":
        median = numeric[~mask].median()
        result.loc[mask, column] = median
        return result
    result.loc[mask, column] = numeric.clip(lower, upper)[mask]
    return result


def format_dates_placeholder() -> None:  # pragma: no cover - kept for API symmetry
    return None


def apply_formatting_rules(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a configured FormattingRule to a copy of df (used during export)."""
    result = df.copy()
    if rule.mapping_field and rule.mapping_entries and rule.mapping_field in result.columns:
        result = replace_by_mapping(result, rule.mapping_field, rule.mapping_entries)
    for column in rule.number_fields:
        if column in result.columns:
            result = format_numbers(result, column, rule.decimal_places, rule.number_format)
    for column in rule.date_fields:
        if column in result.columns:
            result = standardize_dates(result, column, rule.date_format)
    if rule.string_processing_mode and rule.string_processing_mode != "none":
        for column in rule.string_fields:
            if column in result.columns:
                result = process_strings(result, column, rule.string_processing_mode)
    return result


def _np_module_guard() -> bool:  # pragma: no cover
    return bool(np.isfinite(0.0))
