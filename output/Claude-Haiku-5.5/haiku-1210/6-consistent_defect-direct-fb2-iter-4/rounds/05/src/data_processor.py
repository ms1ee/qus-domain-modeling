"""Data format operations and data cleaning transformations."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from analysis import (
    as_numeric,
    check_column,
    clean_missing,
    detect_field_type,
    iqr_bounds,
    ordered_value_counts,
    parse_dates,
    zscore_outlier_mask,
    zscore_series,
)

# (label, delimiter) pairs used for interactive selection.
DELIMITER_CHOICES: Dict[str, Tuple[str, str]] = {
    "1": ("逗号 ,", ","),
    "2": ("分号 ;", ";"),
    "3": ("竖线 |", "|"),
    "4": ("制表符", "\t"),
    "5": ("空格", " "),
}
QUOTE_MARKS: Dict[str, Tuple[str, str]] = {
    "none": ("", ""),
    "single": ("'", "'"),
    "double": ('"', '"'),
}
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
DATE_FORMATS: Dict[str, str] = {
    "date": "%Y-%m-%d",
    "datetime": "%Y-%m-%dT%H:%M:%S",
}
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "clip", "median")
FILL_METHODS = ("mean", "median", "mode")

MEAN_ALIASES = {"mean", "average", "avg", "均值", "平均值"}
MEDIAN_ALIASES = {"median", "中位数"}
MODE_ALIASES = {"mode", "most_frequent", "most frequent", "众数", "眾數"}
CUSTOM_PREFIXES = ("custom:", "custom=", "custom ", "自定义:", "自定义=")


def _is_missing(value: Any) -> bool:
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _text(value: Any) -> str:
    """Convert a cell to text; missing values become empty strings."""
    if _is_missing(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _require_numerical(df: pd.DataFrame, column: str) -> None:
    check_column(df, column)
    if detect_field_type(df[column]) != "numerical":
        raise ValueError(f"字段 {column} 不是数值字段。")


# ---------------------------------------------------------------- missing values

def missing_record_stats(df: pd.DataFrame) -> dict:
    """Missing value statistics at record (row) dimension."""
    total = int(len(df))
    missing_per_row = df.isna().sum(axis=1)
    with_missing = int((missing_per_row > 0).sum())
    distribution = {
        int(count): int(records)
        for count, records in missing_per_row.value_counts().sort_index().items()
    }
    return {
        "total_records": total,
        "complete_records": total - with_missing,
        "records_with_missing": with_missing,
        "missing_record_ratio": (with_missing / total) if total else 0.0,
        "missing_count_distribution": distribution,
    }


def delete_missing_records(df: pd.DataFrame) -> pd.DataFrame:
    """Delete every record that contains at least one missing value."""
    return df.dropna().reset_index(drop=True)


def _canonical_method(method: str) -> str:
    return str(method).strip().lower()


def _resolve_fill_value(values: pd.Series, method: str) -> float:
    text = str(method).strip()
    lowered = _canonical_method(method)
    if lowered in MEAN_ALIASES:
        value = values.mean()
    elif lowered in MEDIAN_ALIASES:
        value = values.median()
    elif lowered in MODE_ALIASES:
        counts = ordered_value_counts(values)
        value = counts.index[0] if len(counts) else np.nan
    elif lowered.startswith(CUSTOM_PREFIXES):
        raw = re.split(r"[:=]| ", text, maxsplit=1)[-1].strip()
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError(f"自定义填充值无效: {raw}") from exc
    else:
        raise ValueError("填充方式无效，应为 mean、median、mode 或 custom:数值。")
    if _is_missing(value):
        raise ValueError("无法计算填充值（字段没有有效数值）。")
    return float(value)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of a column.

    method: 'mean', 'median', 'mode', or 'custom:<number>'.
    Mean, median and custom filling apply to numerical fields. Mode filling is
    also supported for categorical/text fields (most frequent non-missing value).
    Returns the filled DataFrame (a new object).
    """
    check_column(df, column)
    lowered = _canonical_method(method)
    if lowered in MODE_ALIASES and detect_field_type(df[column]) != "numerical":
        cleaned = clean_missing(df[column])
        counts = ordered_value_counts(cleaned)
        if len(counts) == 0:
            raise ValueError("无法计算填充值（字段没有有效取值）。")
        result = df.copy()
        result[column] = cleaned.fillna(counts.index[0])
        return result

    _require_numerical(df, column)
    values = as_numeric(df[column])
    result = df.copy()
    if values.isna().sum() == 0:
        return result
    fill_value = _resolve_fill_value(values, method)
    result[column] = values.fillna(fill_value)
    return result


# ---------------------------------------------------------------- row / column transform

def row_to_column(
    df: pd.DataFrame,
    key_column: str,
    value_columns: List[Any],
    delimiter: str = ",",
    connector: str = " ",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """Row-to-column conversion.

    Each record is built from the selected value columns: every value is wrapped
    with prefix/suffix and fields are joined by connector. Records sharing the same
    key are aggregated into one cell joined by delimiter. Output: one row per key.
    """
    check_column(df, key_column)
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for column in value_columns:
        check_column(df, column)
    work = df[[key_column] + [c for c in value_columns if c != key_column]].copy()
    records = [
        connector.join(f"{prefix}{_text(value)}{suffix}" for value in row)
        for row in df[list(value_columns)].itertuples(index=False, name=None)
    ]
    work["_record"] = records
    grouped = work.groupby(key_column, sort=False)["_record"].agg(lambda items: delimiter.join(items))
    result = grouped.reset_index()
    result.columns = [str(key_column), "合并结果"]
    return result


def column_to_row(
    df: pd.DataFrame,
    columns: List[Any],
    connector: str = "",
    prefix: str = "",
    suffix: str = "",
    quote_mode: str = "none",
) -> pd.DataFrame:
    """Column-to-row conversion (row-by-row mode).

    For every record the selected columns are combined into one text cell. The
    delimiter is always a comma. The connector is placed right after each comma
    (before each element). quote_mode is 'none', 'single' or 'double'.
    """
    if quote_mode not in QUOTE_MARKS:
        raise ValueError("文本标记方式无效。")
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        check_column(df, column)
    left, right = QUOTE_MARKS[quote_mode]
    lines = []
    for row in df[list(columns)].itertuples(index=False, name=None):
        parts = []
        for value in row:
            body = f"{prefix}{_text(value)}{suffix}"
            if quote_mode == "single":
                body = body.replace("'", "''")
            elif quote_mode == "double":
                body = body.replace('"', '""')
            parts.append(connector + left + body + right)
        lines.append(",".join(parts))
    return pd.DataFrame({"逐行结果": lines})


# ---------------------------------------------------------------- formatting

def parse_mapping_text(text: str) -> Dict[str, str]:
    """Parse 'key=value;key2=value2' into a dictionary."""
    mapping: Dict[str, str] = {}
    for item in text.split(";"):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射格式错误: '{item}'，应为 原值=新值。")
        key, _, value = item.partition("=")
        key = key.strip()
        if not key:
            raise ValueError(f"映射原值不能为空: '{item}'。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射关系不能为空。")
    return mapping


def replace_enum(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key=value mapping."""
    check_column(df, column)
    if not mapping:
        raise ValueError("映射关系不能为空。")
    result = df.copy()
    result[column] = result[column].map(
        lambda value: value if _is_missing(value) else mapping.get(_text(value), value)
    )
    return result


def format_numeric(df: pd.DataFrame, column: str, mode: str = "decimal", decimals: int = 2) -> pd.DataFrame:
    """Numerical formatting: decimal rounding, percentage or scientific notation."""
    _require_numerical(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式模式无效。")
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0~10 之间的整数。")
    values = as_numeric(df[column])
    result = df.copy()
    if mode == "decimal":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "date") -> pd.DataFrame:
    """Standardise dates to ISO 8601 ('date' => YYYY-MM-DD, 'datetime' => YYYY-MM-DDTHH:MM:SS).

    Values that cannot be parsed are kept unchanged.
    """
    check_column(df, column)
    if fmt not in DATE_FORMATS:
        raise ValueError("日期格式仅支持 date 或 datetime（ISO 8601）。")
    original = df[column]
    parsed = parse_dates(original)
    if original.notna().any() and parsed.notna().sum() == 0:
        raise ValueError(f"字段 {column} 无法识别为日期。")
    formatted = parsed.dt.strftime(DATE_FORMATS[fmt])
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    check_column(df, column)
    transforms = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "trim": lambda s: re.sub(r"\s+", " ", s).strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "remove_special": lambda s: re.sub(r"[^\w\s]", "", s),
    }
    if mode not in transforms:
        raise ValueError("字符串处理模式无效。")
    transform = transforms[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda value: value if _is_missing(value) else transform(str(value))
    )
    return result


# ---------------------------------------------------------------- outliers / normalisation

def normalize_zscore(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Add a Z-score normalised column named '<column>_zscore'."""
    _require_numerical(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = zscore_series(df, column).round(4)
    return result


def handle_outliers(
    df: pd.DataFrame,
    column: str,
    method: str = "iqr",
    action: str = "mark",
    threshold: float = 3.0,
) -> Tuple[pd.DataFrame, int]:
    """Detect outliers (IQR or Z-score) and mark, clip or replace them.

    action: 'mark' adds a boolean column '<column>_outlier';
            'clip' truncates outliers to the bounds;
            'median' replaces outliers with the median of non-outlier values.
    Returns (new DataFrame, number of outliers detected).
    """
    _require_numerical(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法无效，应为 iqr 或 zscore。")
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")

    values = as_numeric(df[column])
    if method == "iqr":
        lower, upper = iqr_bounds(df[column])
        mask = (values < lower) | (values > upper)
    else:
        mask = zscore_outlier_mask(df, column, threshold)
        mean = values.mean()
        std = values.std(ddof=0)
        lower = mean - threshold * std
        upper = mean + threshold * std

    result = df.copy()
    if action == "mark":
        result[f"{column}_outlier"] = mask.astype(bool)
    elif action == "clip":
        result[column] = values.clip(lower, upper)
    else:
        normal_values = values[~mask]
        if normal_values.dropna().empty:
            raise ValueError("没有非异常值可用于计算替换中位数。")
        result[column] = values.mask(mask, normal_values.median())
    return result, int(mask.sum())


# ---------------------------------------------------------------- export format rules

def apply_format_rule(df: pd.DataFrame, rule: dict) -> pd.DataFrame:
    """Apply a single formatting rule to df."""
    kind = rule.get("type")
    column = rule.get("column")
    params = rule.get("params", {})
    if kind == "enum":
        return replace_enum(df, column, params["mapping"])
    if kind == "numeric":
        return format_numeric(df, column, params.get("mode", "decimal"), params.get("decimals", 2))
    if kind == "date":
        return standardize_dates(df, column, params.get("fmt", "date"))
    if kind == "string":
        return process_strings(df, column, params["mode"])
    raise ValueError(f"未知的格式规则类型: {kind}")


def apply_format_rules(df: pd.DataFrame, rules: List[dict]) -> pd.DataFrame:
    """Apply all rules in order; rules whose column is absent are skipped."""
    result = df.copy()
    for rule in rules:
        if rule.get("column") not in result.columns:
            continue
        result = apply_format_rule(result, rule)
    return result


def describe_rule(rule: dict) -> str:
    """Human readable description of a formatting rule."""
    kind = rule.get("type")
    column = rule.get("column")
    params = rule.get("params", {})
    if kind == "enum":
        pairs = "; ".join(f"{k}={v}" for k, v in params.get("mapping", {}).items())
        return f"[枚举替换] 字段 {column}: {pairs}"
    if kind == "numeric":
        return f"[数值格式] 字段 {column}: 模式={params.get('mode')}, 小数位={params.get('decimals')}"
    if kind == "date":
        return f"[日期标准化] 字段 {column}: 格式={params.get('fmt')}"
    if kind == "string":
        return f"[字符串处理] 字段 {column}: 模式={params.get('mode')}"
    return f"[未知规则] {rule}"
