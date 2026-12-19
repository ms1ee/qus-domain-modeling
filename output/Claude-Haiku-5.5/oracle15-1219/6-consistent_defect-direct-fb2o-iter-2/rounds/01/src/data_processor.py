"""Data format operations, formatting rules and content cleaning."""

from __future__ import annotations

import re
import warnings

import numpy as np
import pandas as pd

from analysis import (
    detect_outlier_mask,
    ensure_column,
    ensure_numeric,
    iqr_bounds,
    is_numeric_column,
    zscore_series,
)

QUOTE_MODES = {"none": "", "single": "'", "double": '"'}
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
OUTLIER_ACTIONS = ("mark", "clip", "median", "delete")


# ---------------------------------------------------------------------------
# Row-column transformation
# ---------------------------------------------------------------------------

def row_to_column(df: pd.DataFrame, key_column, value_column, delimiter: str = ",",
                  prefix: str = "", suffix: str = "", connector: str = "") -> pd.DataFrame:
    """Row-to-column conversion: values sharing the same key are aggregated into one cell.

    Each value is formatted as prefix + value + suffix. Consecutive items are joined by
    delimiter + connector. Output columns: [key_column, "合并结果"].
    """
    ensure_column(df, key_column)
    ensure_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同")
    sub = df[[key_column, value_column]].dropna()
    if sub.empty:
        raise ValueError("没有可用于转换的有效数据")
    items = prefix + sub[value_column].astype(str) + suffix
    work = pd.DataFrame({"_key": sub[key_column].values, "_item": items.values})
    separator = delimiter + connector
    grouped = (
        work.groupby("_key", sort=False)["_item"]
        .agg(lambda values: separator.join(values))
        .reset_index()
    )
    grouped.columns = [key_column, "合并结果"]
    return grouped


def column_to_row(df: pd.DataFrame, columns: list, quote_mode: str = "none",
                  prefix: str = "", suffix: str = "", connector: str = "") -> pd.DataFrame:
    """Row-by-row conversion: selected fields of each row are merged into one text string.

    The delimiter is always a comma; the connector is inserted after each comma.
    quote_mode: 'none', 'single' (') or 'double' (").
    Output: single column '行合并结果'.
    """
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    if not columns:
        raise ValueError("请至少选择一个字段")
    for column in columns:
        ensure_column(df, column)
    quote = QUOTE_MODES[quote_mode]
    separator = "," + connector
    results = []
    for _, row in df[columns].iterrows():
        parts = []
        for column in columns:
            value = row[column]
            if pd.isna(value):
                continue
            parts.append(f"{quote}{prefix}{value}{suffix}{quote}")
        results.append(separator.join(parts))
    return pd.DataFrame({"行合并结果": results})


# ---------------------------------------------------------------------------
# Data formatting
# ---------------------------------------------------------------------------

def replace_enum_values(df: pd.DataFrame, column, mapping: dict) -> pd.DataFrame:
    """Replace enumerated values using a {original: new} mapping. Unmapped values are kept."""
    ensure_column(df, column)
    if not mapping:
        raise ValueError("映射关系为空")
    result = df.copy()

    def _lookup(value):
        if pd.isna(value):
            return value
        if value in mapping:
            return mapping[value]
        return mapping.get(str(value), value)

    result[column] = result[column].map(_lookup)
    return result


def format_numeric(df: pd.DataFrame, columns: list, decimals: int = 2,
                   mode: str = "decimal") -> pd.DataFrame:
    """Numeric formatting: decimal rounding, percentage string, or scientific notation string."""
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not 0 <= decimals <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间")
    for column in columns:
        ensure_numeric(df, column)
    result = df.copy()
    for column in columns:
        values = result[column].astype(float)
        if mode == "decimal":
            result[column] = values.round(decimals)
        elif mode == "percent":
            result[column] = values.map(
                lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
        else:
            result[column] = values.map(
                lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df: pd.DataFrame, column, iso_format: str = "date") -> pd.DataFrame:
    """Standardize a date column to ISO 8601.

    iso_format: 'date' -> YYYY-MM-DD ; 'datetime' -> YYYY-MM-DDTHH:MM:SS.
    Values that cannot be parsed are kept unchanged.
    """
    ensure_column(df, column)
    if iso_format not in DATE_FORMATS:
        raise ValueError(f"不支持的日期格式：{iso_format}")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(DATE_FORMATS[iso_format])
    result[column] = formatted.where(parsed.notna(), result[column])
    return result


def _apply_string_mode(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip":
        return text.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)
    raise ValueError(f"不支持的字符串处理方式：{mode}")


def process_strings(df: pd.DataFrame, columns: list, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    for column in columns:
        ensure_column(df, column)
    result = df.copy()
    for column in columns:
        result[column] = result[column].map(
            lambda v: _apply_string_mode(v, mode) if isinstance(v, str) else v)
    return result


def apply_format_rules(df: pd.DataFrame, rules: dict) -> pd.DataFrame:
    """Apply configured formatting rules.

    rules keys (all optional):
      decimals: int, rounds all numeric columns
      date_format: 'date' | 'datetime', applied to date_columns
      date_columns: list
      string_mode: one of STRING_MODES, applied to string_columns
      string_columns: list
    """
    if not rules:
        return df
    result = df.copy()
    decimals = rules.get("decimals")
    if decimals is not None:
        for column in result.columns:
            if is_numeric_column(result[column]):
                result[column] = result[column].round(decimals)
    date_format = rules.get("date_format")
    if date_format:
        for column in rules.get("date_columns", []):
            if column in result.columns:
                result = standardize_dates(result, column, date_format)
    string_mode = rules.get("string_mode")
    if string_mode:
        columns = [c for c in rules.get("string_columns", []) if c in result.columns]
        if columns:
            result = process_strings(result, columns, string_mode)
    return result


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def missing_summary(df: pd.DataFrame) -> dict:
    """Record-level missing value statistics (no per-field statistics)."""
    total = len(df)
    if total == 0:
        raise ValueError("数据为空，无法统计")
    missing_per_record = df.isna().sum(axis=1)
    records_with_missing = int((missing_per_record > 0).sum())
    distribution = missing_per_record.value_counts().sort_index()
    return {
        "total_records": total,
        "complete_records": total - records_with_missing,
        "missing_records": records_with_missing,
        "missing_record_ratio": records_with_missing / total,
        "distribution": {int(k): int(v) for k, v in distribution.items()},
    }


def delete_missing_records(df: pd.DataFrame) -> pd.DataFrame:
    """Delete every record that contains a missing value."""
    return df.dropna().reset_index(drop=True)


def _first_mode(series: pd.Series):
    """Most frequent non-missing value; ties are resolved by first occurrence."""
    valid = series.dropna()
    if valid.empty:
        return np.nan
    counts = valid.value_counts()
    top = counts.max()
    candidates = set(counts[counts == top].index)
    for value in valid:
        if value in candidates:
            return value
    return np.nan


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a field.

    method: 'mode' (any field), 'mean' / 'median' / a custom numeric value (numerical fields only).
    Returns the filled DataFrame (a copy).
    """
    ensure_column(df, column)
    result = df.copy()
    series = result[column]
    text = str(method).strip().lower()
    if text == "mode":
        value = _first_mode(series)
    elif text == "mean":
        ensure_numeric(df, column)
        value = series.mean()
    elif text == "median":
        ensure_numeric(df, column)
        value = series.median()
    else:
        ensure_numeric(df, column)
        try:
            value = float(method)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"无效的填充方式：{method}") from exc
        if not np.isfinite(value):
            raise ValueError("自定义填充值必须为有限数值")
    if pd.isna(value):
        raise ValueError("该字段没有有效值，无法计算填充值")
    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------------------
# Outliers and normalization
# ---------------------------------------------------------------------------

def zscore_transform(df: pd.DataFrame, column, threshold: float) -> pd.DataFrame:
    """Add Z-score column and a flag column for |z| greater than the threshold."""
    ensure_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0")
    result = df.copy()
    z_values = zscore_series(result[column])
    result[f"{column}_zscore"] = z_values
    result[f"{column}_zscore异常"] = z_values.abs() > threshold
    return result


def handle_outliers(df: pd.DataFrame, column, action: str) -> pd.DataFrame:
    """Handle IQR outliers.

    action: 'mark' (add flag column), 'clip' (clip to IQR bounds),
            'median' (replace with median), 'delete' (remove the records).
    """
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    ensure_numeric(df, column)
    result = df.copy()
    mask = detect_outlier_mask(result, column)
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "clip":
        lower, upper, _, _ = iqr_bounds(result[column])
        result[column] = result[column].clip(lower, upper)
    elif action == "median":
        median = result[column].median()
        result.loc[mask, column] = median
    else:
        result = result.loc[~mask].reset_index(drop=True)
    return result
