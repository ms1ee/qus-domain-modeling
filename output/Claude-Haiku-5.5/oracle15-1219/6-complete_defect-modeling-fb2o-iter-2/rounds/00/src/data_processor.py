"""Data cleaning and formatting: missing values, outliers, Z-score,
value mapping, numeric/date/string formatting and export formatting rules."""
from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

import numpy as np
import pandas as pd

from src.analysis import is_date_column, is_numeric_column, iqr_bounds

FILL_METHODS = ("delete", "mean", "median", "mode", "ffill", "bfill")
CONSTANT_PREFIX = "constant:"
NUMBER_FORMATS = ("decimal", "percent", "scientific")
OUTLIER_HANDLING_MODES = ("mark", "clip", "median")
STRING_PROCESSING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")

_STRING_FUNCS: dict[str, Callable[[str], str]] = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "trim": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\s\u4e00-\u9fff]", "", s),
}


@dataclass
class FormattingRule:
    """Formatting rule applied to data during export (None means not configured)."""
    decimal_places: int | None = None
    number_format: str | None = None
    date_format: str | None = None
    string_processing_mode: str | None = None

    def is_empty(self) -> bool:
        return all(v is None for v in (self.decimal_places, self.number_format,
                                       self.date_format, self.string_processing_mode))


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def _numeric_column(df: pd.DataFrame, column: str) -> pd.Series:
    _require_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段")
    return pd.to_numeric(df[column], errors="coerce").astype(float)


# ---------------- Missing values ----------------

def get_missing_statistics(df: pd.DataFrame) -> dict:
    """Missing value statistics by field and by record."""
    total_rows = len(df)
    missing_counts = df.isna().sum()
    by_field = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数量": missing_counts.values.astype(int),
        "缺失比例": (missing_counts.values / total_rows) if total_rows else np.zeros(len(df.columns)),
    })
    row_missing = df.isna().sum(axis=1)
    mask = (row_missing > 0).values
    by_record = pd.DataFrame({
        "行号": np.where(mask)[0] + 1,
        "缺失字段数": row_missing.values[mask].astype(int),
    })
    record_count = int(mask.sum())
    return {
        "by_field": by_field,
        "by_record": by_record,
        "total_missing": int(missing_counts.sum()),
        "missing_record_count": record_count,
        "missing_record_rate": (record_count / total_rows) if total_rows else 0.0,
    }


def handle_missing_values_fill(df, column, method):
    """Delete or fill missing values of one column.

    method: "delete", "mean", "median", "mode", "ffill", "bfill",
            or "constant:<value>".
    Returns a new DataFrame.
    """
    _require_column(df, column)
    result = df.copy()
    series = result[column]
    if not isinstance(method, str):
        raise ValueError("填充方式无效")
    if method == "delete":
        return result[series.notna()].reset_index(drop=True)
    if method in ("mean", "median"):
        if not is_numeric_column(series):
            raise ValueError("均值/中位数填充仅适用于数值型字段")
        numeric = pd.to_numeric(series, errors="coerce").astype(float)
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有有效数值，无法计算填充值")
        result[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效取值，无法进行众数填充")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method.startswith(CONSTANT_PREFIX):
        value = method[len(CONSTANT_PREFIX):]
        if is_numeric_column(series):
            try:
                fill = float(value)
            except ValueError as exc:
                raise ValueError("数值型字段的常数填充值必须为数字") from exc
            result[column] = pd.to_numeric(series, errors="coerce").astype(float).fillna(fill)
        else:
            result[column] = series.fillna(value)
    else:
        raise ValueError(f"不支持的填充方式: {method}")
    return result


def delete_rows_with_missing(df: pd.DataFrame, columns: list | None = None) -> pd.DataFrame:
    """Delete records containing missing values (in given columns, or all columns)."""
    if columns:
        for c in columns:
            _require_column(df, c)
    return df.dropna(subset=columns or None).reset_index(drop=True)


# ---------------- Outliers and Z-score ----------------

def handle_outliers(df: pd.DataFrame, column: str, mode: str) -> tuple[pd.DataFrame, dict]:
    """Handle IQR outliers: mark (new flag column), clip (limit to bounds), median (replace with median)."""
    if mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式无效")
    lower, upper = iqr_bounds(df, column)
    numeric = _numeric_column(df, column)
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_异常标记"] = mask.values
    elif mode == "clip":
        result[column] = numeric.clip(lower, upper)
    else:
        result[column] = numeric.mask(mask, numeric.median())
    info = {"lower_bound": lower, "upper_bound": upper, "outlier_count": int(mask.sum())}
    return result, info


def zscore_normalize(df: pd.DataFrame, column: str) -> tuple[pd.DataFrame, dict]:
    """Z-score normalization; adds column '<column>_zscore'."""
    numeric = _numeric_column(df, column)
    values = numeric.dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值")
    mean = float(values.mean())
    std = float(values.std(ddof=0))
    if std == 0 or np.isnan(std):
        raise ValueError("标准差为0，无法进行Z-score标准化")
    result = df.copy()
    result[f"{column}_zscore"] = (numeric - mean) / std
    return result, {"mean": mean, "standard_deviation": std}


# ---------------- Formatting ----------------

def load_mapping_table(path: str) -> dict[str, str]:
    """Load key-value mapping table: first column = original value, second column = new value."""
    path = os.path.abspath(path.strip().strip('"'))
    if not os.path.isfile(path):
        raise ValueError("映射文件不存在，请检查路径")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            table = pd.read_csv(path, dtype=str)
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, dtype=str)
        else:
            raise ValueError("映射文件仅支持 .xlsx/.xls/.csv 格式")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"无法读取映射文件: {exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值")
    table = table.iloc[:, :2].dropna()
    mapping = {str(k).strip(): str(v).strip() for k, v in zip(table.iloc[:, 0], table.iloc[:, 1])}
    if not mapping:
        raise ValueError("映射表为空")
    return mapping


def replace_by_mapping(df: pd.DataFrame, column: str, mapping: dict[str, str]) -> pd.DataFrame:
    """Enumerated value replacement using a key-value mapping."""
    _require_column(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v)
    return result


def format_numeric(df: pd.DataFrame, column: str, decimal_places: int, number_format: str) -> pd.DataFrame:
    """Numerical formatting: decimal / percent / scientific notation."""
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式无效")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为0到10之间的整数")
    numeric = _numeric_column(df, column)
    result = df.copy()
    if number_format == "decimal":
        result[column] = numeric.round(decimal_places)
    elif number_format == "percent":
        result[column] = numeric.map(
            lambda x: f"{x * 100:.{decimal_places}f}%" if pd.notna(x) else None)
    else:
        result[column] = numeric.map(
            lambda x: f"{x:.{decimal_places}e}" if pd.notna(x) else None)
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str) -> pd.DataFrame:
    """Date type standardization into the given strftime format."""
    _require_column(df, column)
    try:
        datetime(2000, 1, 1).strftime(date_format)
    except ValueError as exc:
        raise ValueError("无效的日期格式") from exc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    result = df.copy()
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), None)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    _require_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理模式无效")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(str(v)) if pd.notna(v) else v)
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply configured formatting rule to all matching columns of df."""
    result = df.copy()
    if rule is None or rule.is_empty():
        return result
    for column in list(result.columns):
        series = result[column]
        if is_numeric_column(series):
            if rule.decimal_places is not None or rule.number_format:
                decimals = rule.decimal_places if rule.decimal_places is not None else 2
                result = format_numeric(result, column, decimals, rule.number_format or "decimal")
        elif rule.date_format and is_date_column(series):
            result = standardize_dates(result, column, rule.date_format)
        elif rule.string_processing_mode and pd.api.types.is_object_dtype(series):
            result = process_strings(result, column, rule.string_processing_mode)
    return result
