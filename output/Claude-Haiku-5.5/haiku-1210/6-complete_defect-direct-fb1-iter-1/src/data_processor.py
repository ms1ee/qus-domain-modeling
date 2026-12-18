"""Data format operations (transformations) and content cleaning helpers."""
from __future__ import annotations

import re
import warnings
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
QUOTE_MODES = ("none", "single", "double")

_SPECIAL_CHARS = re.compile(r"[^\w\s]")
_SPACES = re.compile(r"\s+")


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of a column.

    method: 'mean', 'median', 'mode', 'ffill', 'bfill', 'zero'.
    Returns the filled DataFrame (a copy).
    """
    _require_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式: {method}，可选: {', '.join(FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median", "zero") and not _is_numeric(series):
        raise ValueError("均值、中位数和填充为 0 仅适用于数值字段")
    if series.isna().sum() == 0:
        return result

    if method == "mean":
        value = series.mean()
    elif method == "median":
        value = series.median()
    elif method == "zero":
        value = 0

    if method in ("mean", "median", "zero"):
        if pd.isna(value):
            raise ValueError("字段全部为空，无法计算填充值")
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("字段全部为空，无法计算众数")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def missing_by_field(df: pd.DataFrame) -> pd.DataFrame:
    """Missing value statistics per field."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "field": str(col),
            "missing_count": missing,
            "missing_ratio": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["field", "missing_count", "missing_ratio"])


def missing_by_record(df: pd.DataFrame) -> pd.DataFrame:
    """Missing value statistics per record; only records with at least one missing value."""
    n_cols = len(df.columns)
    counts = df.isna().sum(axis=1).values
    ratio = counts / n_cols if n_cols else counts * 0.0
    table = pd.DataFrame({
        "record_no": range(1, len(df) + 1),
        "missing_count": counts,
        "missing_ratio": ratio,
    })
    return table[table["missing_count"] > 0].reset_index(drop=True)


def drop_missing(df: pd.DataFrame, column: Optional[str] = None) -> pd.DataFrame:
    """Delete records containing missing values (in any column, or in the given column)."""
    if column is None:
        return df.dropna().copy()
    _require_column(df, column)
    return df.dropna(subset=[column]).copy()


# ---------------------------------------------------------------------------
# Enumerated replacement, numeric / date / string formatting
# ---------------------------------------------------------------------------

def replace_enum(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values according to a key-value mapping table."""
    _require_column(df, column)
    result = df.copy()

    def convert(value: Any) -> Any:
        if pd.isna(value):
            return value
        if value in mapping:
            return mapping[value]
        return mapping.get(str(value), value)

    result[column] = result[column].map(convert)
    return result


def format_numeric(df: pd.DataFrame, column: str, decimals: int, mode: str) -> pd.DataFrame:
    """Numerical formatting.

    decimal    - round to `decimals` places (stays numeric)
    percent    - e.g. 0.1234 -> '12.34%' (text)
    scientific - e.g. 12345 -> '1.23e+04' (text)
    """
    _require_column(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError(f"不支持的数值格式化方式: {mode}")
    if not 0 <= decimals <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间")
    if not _is_numeric(df[column]):
        raise ValueError("数值格式化仅适用于数值字段")
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: v if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = series.map(
            lambda v: v if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def _parse_dates(series: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(series, errors="coerce")


def standardize_dates(df: pd.DataFrame, column: str, fmt: str) -> Tuple[pd.DataFrame, int]:
    """Standardize date values to the format `fmt` (strftime pattern).

    Returns (result DataFrame, number of values that could not be parsed).
    Unparsable values are kept unchanged.
    """
    _require_column(df, column)
    try:
        datetime(2000, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式: {fmt}") from exc
    result = df.copy()
    series = result[column]
    parsed = _parse_dates(series)
    failed = int((parsed.isna() & series.notna()).sum())
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), series)
    return result, failed


def _apply_to_strings(value: Any, func) -> Any:
    if isinstance(value, str):
        return func(value)
    return value


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing applied to text values.

    upper / lower / title         - case conversion
    strip                         - trim and collapse inner whitespace
    remove_spaces                 - remove all whitespace
    filter_special                - remove special characters (keep letters, digits, underscore, whitespace)
    """
    _require_column(df, column)
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "strip": lambda s: _SPACES.sub(" ", s.strip()),
        "remove_spaces": lambda s: _SPACES.sub("", s),
        "filter_special": lambda s: _SPECIAL_CHARS.sub("", s),
    }
    if mode not in funcs:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    func = funcs[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: _apply_to_strings(v, func))
    return result


# ---------------------------------------------------------------------------
# Row-column transformations
# ---------------------------------------------------------------------------

def _quote(text: str, quote_mode: str) -> str:
    if quote_mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if quote_mode == "double":
        return '"' + text.replace('"', '""') + '"'
    return text


def transform_row_to_column(
    df: pd.DataFrame,
    key_column: str,
    value_column: str,
    delimiter: str = ",",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """Row-to-column conversion (aggregation).

    Rows sharing the same key are merged into one row. Each value is wrapped
    with prefix/suffix and the wrapped values are joined by `delimiter`.
    Returns a DataFrame with columns [key_column, value_column].
    """
    _require_column(df, key_column)
    _require_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同")
    work = df[[key_column, value_column]].dropna(subset=[key_column, value_column])

    def merge(values: pd.Series) -> str:
        return delimiter.join(f"{prefix}{v}{suffix}" for v in values.astype(str))

    merged = work.groupby(key_column, sort=False)[value_column].agg(merge)
    return merged.reset_index()


def transform_column_to_row(
    df: pd.DataFrame,
    columns: List[str],
    delimiter: str = ",",
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
    quote_mode: str = "none",
    output_column: str = "combined",
) -> pd.DataFrame:
    """Column-to-row conversion (row-by-row mode).

    For every row, the selected columns are combined into one text value:
    each item is prefix + [field name + connector] + (optionally quoted) value + suffix,
    and the items are joined by `delimiter`.
    quote_mode: 'none', 'single' (') or 'double' (") text marking.
    Returns a DataFrame with a single column `output_column`.
    """
    if not columns:
        raise ValueError("请至少选择一个字段")
    for col in columns:
        _require_column(df, col)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式: {quote_mode}")

    name_prefix_list = [f"{col}{connector}" if connector else "" for col in columns]
    records: List[str] = []
    for _, row in df[columns].iterrows():
        items = []
        for idx, col in enumerate(columns):
            value = row[col]
            text = "" if pd.isna(value) else _quote(str(value), quote_mode)
            items.append(f"{prefix}{name_prefix_list[idx]}{text}{suffix}")
        records.append(delimiter.join(items))
    return pd.DataFrame({output_column: records})


# ---------------------------------------------------------------------------
# Export format rules
# ---------------------------------------------------------------------------

def apply_format_rules(df: pd.DataFrame, rules: List[Dict[str, Any]]) -> pd.DataFrame:
    """Apply a list of configured formatting rules to a DataFrame."""
    result = df
    for rule in rules:
        op = rule["op"]
        if op == "number":
            result = format_numeric(result, rule["column"], rule["decimals"], rule["mode"])
        elif op == "date":
            result, _ = standardize_dates(result, rule["column"], rule["format"])
        elif op == "string":
            result = process_strings(result, rule["column"], rule["mode"])
        elif op == "enum":
            result = replace_enum(result, rule["column"], rule["mapping"])
        else:
            raise ValueError(f"未知的格式规则类型: {op}")
    return result


def describe_rule(rule: Dict[str, Any]) -> str:
    """Human readable description of a formatting rule."""
    op = rule["op"]
    if op == "number":
        return f"数值格式化: 字段={rule['column']}, 小数位={rule['decimals']}, 方式={rule['mode']}"
    if op == "date":
        return f"日期标准化: 字段={rule['column']}, 格式={rule['format']}"
    if op == "string":
        return f"字符串处理: 字段={rule['column']}, 方式={rule['mode']}"
    if op == "enum":
        return f"枚举值替换: 字段={rule['column']}, 映射条目数={len(rule['mapping'])}"
    return f"未知规则: {rule}"
