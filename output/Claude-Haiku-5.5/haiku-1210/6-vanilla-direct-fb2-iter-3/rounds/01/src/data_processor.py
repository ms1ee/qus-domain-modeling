"""Data format operations (row/column transform, formatting) and content cleaning.

This module is self-contained (it does not depend on other project modules) so that
it can be imported both as ``src.data_processor`` and as a top-level ``data_processor``.
"""

from __future__ import annotations

import re
import warnings
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

QUOTE_MODES: Dict[str, str] = {"none": "", "single": "'", "double": '"'}
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
DATE_FORMAT_ISO = "%Y-%m-%d"
_SPECIAL_CHARS = re.compile(r"[^\w\s]")


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def _to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _to_numeric_checked(series: pd.Series, column: str) -> pd.Series:
    numeric = _to_numeric(series)
    invalid = numeric.isna() & series.notna()
    if invalid.any():
        raise ValueError(f"字段 {column} 含有非数值内容，无法进行数值处理")
    return numeric


def _iqr_bounds(numeric: pd.Series) -> Tuple[float, float, float, float]:
    values = _to_numeric(numeric).dropna()
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def _iqr_mask(numeric: pd.Series) -> pd.Series:
    numeric = _to_numeric(numeric)
    _, _, lower, upper = _iqr_bounds(numeric)
    mask = (numeric < lower) | (numeric > upper)
    return mask.fillna(False).astype(bool)


def _zscore_values(numeric: pd.Series) -> pd.Series:
    numeric = _to_numeric(numeric)
    std = numeric.std()
    if pd.isna(std) or std == 0:
        return pd.Series(np.nan, index=numeric.index)
    return (numeric - numeric.mean()) / std


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of ``column``.

    method: 'mean' | 'median' | 'mode' | 'custom:<value>'.
    Returns a new DataFrame with the filled column.
    """
    _require_column(df, column)
    result = df.copy()
    series = result[column]
    if isinstance(series.dtype, pd.CategoricalDtype):
        series = series.astype(object)

    text = str(method).strip()
    key = text.lower()
    is_num = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)

    if key in ("mean", "median"):
        numeric = _to_numeric(series)
        if not is_num and numeric.notna().sum() == 0 and series.notna().sum() > 0:
            label = "均值" if key == "mean" else "中位数"
            raise ValueError(f"字段 {column} 不是数值型，无法使用{label}填充")
        value = numeric.mean() if key == "mean" else numeric.median()
        if pd.isna(value):
            raise ValueError("字段没有有效数值，无法计算填充值")
        result[column] = numeric.fillna(value) if not is_num else series.fillna(value)
        return result
    if key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("字段没有有效值，无法计算众数")
        value = modes.iloc[0]
    elif key.startswith("custom:"):
        raw = text[len("custom:"):].strip()
        if raw == "":
            raise ValueError("自定义填充值不能为空")
        if is_num:
            try:
                value = float(raw)
            except ValueError:
                raise ValueError(f"字段 {column} 为数值型，自定义填充值必须是数字") from None
        else:
            value = raw
    else:
        raise ValueError(f"不支持的填充方式: {method}")

    result[column] = series.fillna(value)
    return result


def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Return (field-level statistics, record-level statistics)."""
    total = len(df)
    missing = df.isna().sum()
    counts = missing.values.astype(int)
    rates = counts / total if total > 0 else np.zeros(len(counts))
    field_stats = pd.DataFrame(
        {"字段名": [str(c) for c in df.columns], "缺失数量": counts, "缺失比例": rates}
    )
    rows_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    record_stats = pd.DataFrame(
        [
            {"统计项": "总记录数", "数值": total},
            {"统计项": "含缺失值记录数", "数值": rows_with_missing},
            {"统计项": "含缺失值记录比例", "数值": rows_with_missing / total if total else 0.0},
            {"统计项": "完整记录数", "数值": total - rows_with_missing},
        ]
    )
    return field_stats, record_stats


def delete_missing(
    df: pd.DataFrame, how: str = "any", columns: Optional[Sequence[str]] = None
) -> pd.DataFrame:
    """Delete rows with missing values. how: 'any' or 'all'."""
    if how not in ("any", "all"):
        raise ValueError("删除方式必须为 any 或 all")
    subset = None
    if columns:
        for c in columns:
            _require_column(df, c)
        subset = list(columns)
    return df.dropna(how=how, subset=subset).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Row/column transformations
# ---------------------------------------------------------------------------

def row_to_column(
    df: pd.DataFrame,
    key_columns: Union[str, Sequence[str]],
    value_columns: Union[str, Sequence[str]],
    connector: str = ",",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """Aggregate rows sharing the same key(s) into one row.

    Values of each value column are joined with ``connector``; every item is
    wrapped with ``prefix`` and ``suffix``.
    """
    keys = [key_columns] if isinstance(key_columns, str) else list(key_columns)
    values = [value_columns] if isinstance(value_columns, str) else list(value_columns)
    if not keys or not values:
        raise ValueError("必须指定聚合关键字段和值字段")
    if set(keys) & set(values):
        raise ValueError("关键字段与值字段不能重复")
    for c in keys + values:
        _require_column(df, c)

    def _join(series: pd.Series) -> str:
        items = [f"{prefix}{v}{suffix}" for v in series.dropna()]
        return connector.join(items)

    grouped = df.groupby(keys, sort=False, dropna=False)[values].agg(_join)
    return grouped.reset_index()


def detect_delimiter(texts: Iterable[str]) -> str:
    """Detect the most likely delimiter among comma, semicolon, Tab and space."""
    sample = "\n".join(texts)
    counts = {c: sample.count(c) for c in (",", ";", "\t", " ")}
    best_strong = max((",", ";", "\t"), key=lambda c: counts[c])
    if counts[best_strong] > 0:
        return best_strong
    if counts[" "] > 0:
        return " "
    return ","


def column_to_row(
    df: pd.DataFrame,
    column: str,
    delimiter: Optional[str] = None,
    quote: str = "none",
    prefix: str = "",
    suffix: str = "",
    connector: str = ",",
    mode: str = "join",
) -> pd.DataFrame:
    """Split each value of ``column`` by a delimiter and decorate every item.

    delimiter: None for auto detection, or one of ',', ';', ' ', '\\t'.
    quote: 'none' | 'single' | 'double'.
    mode: 'join' -> one converted string per row (items joined by connector);
          'explode' -> each item becomes its own row.
    The result is stored in a new column named '<column>_converted'.
    """
    _require_column(df, column)
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记方式必须为 none、single 或 double")
    if mode not in ("join", "explode"):
        raise ValueError("转换模式必须为 join 或 explode")

    values = df[column]
    if delimiter is None:
        delimiter = detect_delimiter(values.dropna().astype(str))
    q = QUOTE_MODES[quote]
    new_col = f"{column}_converted"

    def _items(value: Any) -> List[str]:
        if pd.isna(value):
            return []
        text = str(value)
        parts = text.split() if delimiter == " " else text.split(delimiter)
        return [f"{q}{prefix}{p.strip()}{suffix}{q}" for p in parts if p.strip()]

    if mode == "join":
        result = df.copy()
        result[new_col] = [connector.join(_items(v)) for v in values]
        return result

    result = df.copy()
    item_lists = [_items(v) for v in values]
    result[new_col] = pd.Series(item_lists, index=result.index, dtype=object)
    return result.explode(new_col, ignore_index=True)


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def replace_enum(df: pd.DataFrame, column: str, mapping: Mapping[Any, Any]) -> pd.DataFrame:
    """Replace enumerated values of ``column`` using a key-value mapping."""
    _require_column(df, column)
    if not mapping:
        raise ValueError("映射表为空，无法进行替换")
    normalized = {str(k).strip(): v for k, v in mapping.items()}

    def _map(value: Any) -> Any:
        if pd.isna(value):
            return value
        return normalized.get(str(value).strip(), value)

    result = df.copy()
    result[column] = df[column].map(_map)
    return result


def format_numeric(
    df: pd.DataFrame,
    columns: Sequence[str],
    decimals: int = 2,
    mode: str = "decimal",
) -> pd.DataFrame:
    """Format numerical columns.

    mode: 'decimal' (round to decimals), 'percent' (x100 with % suffix),
          'scientific' (scientific notation with decimals).
    """
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式化模式必须为 decimal、percent 或 scientific")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数")

    result = df.copy()
    for col in columns:
        _require_column(result, col)
        numeric = _to_numeric_checked(result[col], col)
        if mode == "decimal":
            result[col] = numeric.round(decimals)
        elif mode == "percent":
            result[col] = numeric.map(
                lambda v: None if pd.isna(v) else f"{v * 100:.{decimals}f}%"
            )
        else:
            result[col] = numeric.map(
                lambda v: None if pd.isna(v) else f"{v:.{decimals}e}"
            )
    return result


def convert_dates(df: pd.DataFrame, column: str, fmt: str = DATE_FORMAT_ISO) -> pd.DataFrame:
    """Standardize date values of ``column`` to the given strftime format.

    Unparseable values become empty.
    """
    _require_column(df, column)
    if not fmt:
        raise ValueError("日期格式不能为空")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna())
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: upper, lower, title, strip, remove_spaces, filter_special."""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式不合法")
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "strip": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: _SPECIAL_CHARS.sub("", s),
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_format_rules(df: pd.DataFrame, rules: Sequence[Dict[str, Any]]) -> pd.DataFrame:
    """Apply configured export formatting rules to a DataFrame.

    Rules whose columns do not exist in ``df`` are skipped.
    """
    result = df.copy()
    for rule in rules:
        rule_type = rule.get("type")
        if rule_type == "numeric":
            cols = [c for c in rule.get("columns", []) if c in result.columns]
            if cols:
                result = format_numeric(result, cols, rule.get("decimals", 2), rule.get("mode", "decimal"))
        elif rule_type == "date":
            column = rule.get("column")
            if column in result.columns:
                result = convert_dates(result, column, rule.get("fmt", DATE_FORMAT_ISO))
        elif rule_type == "string":
            column = rule.get("column")
            if column in result.columns:
                result = process_strings(result, column, rule.get("mode", "strip"))
    return result


# ---------------------------------------------------------------------------
# Outliers
# ---------------------------------------------------------------------------

def zscore_normalize(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Add '<column>_zscore' and '<column>_zscore_outlier' (|z| > threshold) columns."""
    _require_column(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0")
    numeric = _to_numeric_checked(df[column], column)
    z = _zscore_values(numeric)
    result = df.copy()
    result[f"{column}_zscore"] = z
    result[f"{column}_zscore_outlier"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result


def handle_outliers(
    df: pd.DataFrame,
    column: str,
    method: str = "iqr",
    action: str = "mark",
    threshold: float = 3.0,
) -> pd.DataFrame:
    """Mark or replace outliers.

    method: 'iqr' or 'zscore' (threshold used).
    action: 'mark' adds '<column>_is_outlier'; 'replace' sets outliers to the median
            of the non-outlier values.
    """
    _require_column(df, column)
    numeric = _to_numeric_checked(df[column], column)
    if method == "iqr":
        mask = _iqr_mask(numeric)
    elif method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0")
        z = _zscore_values(numeric)
        mask = (z.abs() > threshold).fillna(False).astype(bool)
    else:
        raise ValueError("异常值检测方法必须为 iqr 或 zscore")

    result = df.copy()
    if action == "mark":
        result[f"{column}_is_outlier"] = mask
    elif action == "replace":
        valid = numeric[(~mask) & numeric.notna()]
        if valid.empty:
            raise ValueError("没有可用于计算替换值的非异常数据")
        median = valid.median()
        result[column] = numeric.where(~mask, median)
    else:
        raise ValueError("异常值处理方式必须为 mark 或 replace")
    return result
