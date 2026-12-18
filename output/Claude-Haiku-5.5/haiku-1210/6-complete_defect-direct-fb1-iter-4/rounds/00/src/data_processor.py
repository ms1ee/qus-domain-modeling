"""Data preprocessing: missing values, format operations, row/column transformation,
Z-score normalization and outlier handling."""
from __future__ import annotations

import re
import warnings

import pandas as pd

from src.analysis import is_numeric_series, iqr_bounds

MISSING_FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
OUTLIER_METHODS = ("mark", "median", "clip", "delete")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMERIC_MODES = ("decimal", "percent", "scientific")
QUOTE_MODES = ("none", "single", "double")

_QUOTE_WRAPPERS = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}
_STRING_FUNCS = {
    "upper": lambda t: t.upper(),
    "lower": lambda t: t.lower(),
    "title": lambda t: t.title(),
    "strip": lambda t: t.strip(),
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "filter_special": lambda t: re.sub(r"[^0-9A-Za-z_\u4e00-\u9fff\s]", "", t),
}


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在")


def _require_numeric(df, column):
    _check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段")


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: 'mean' | 'median' | 'mode' | 'zero' | 'ffill' | 'bfill'
    Returns the filled DataFrame (a new object; the input is not modified).
    """
    _check_column(df, column)
    if method not in MISSING_FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    result = df.copy()
    series = df[column]
    if method == "mean":
        _require_numeric(df, column)
        result[column] = series.fillna(series.mean())
    elif method == "median":
        _require_numeric(df, column)
        result[column] = series.fillna(series.median())
    elif method == "mode":
        mode_values = series.mode(dropna=True)
        if mode_values.empty:
            raise ValueError(f"字段 '{column}' 没有有效众数，无法填充")
        result[column] = series.fillna(mode_values.iloc[0])
    elif method == "zero":
        _require_numeric(df, column)
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def delete_missing_rows(df, columns=None):
    """Delete records containing missing values (in given columns, or in any column)."""
    if columns:
        for column in columns:
            _check_column(df, column)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def replace_enum_values(df, column, mapping):
    """Replace enumerated values using a key-value mapping table."""
    _check_column(df, column)

    def lookup(value):
        if pd.isna(value):
            return value
        if value in mapping:
            return mapping[value]
        text = str(value)
        if text in mapping:
            return mapping[text]
        if isinstance(value, float) and value.is_integer():
            int_text = str(int(value))
            if int_text in mapping:
                return mapping[int_text]
        return value

    result = df.copy()
    result[column] = df[column].map(lookup)
    return result


def format_numeric(df, column, mode, decimals=2):
    """Numerical formatting: 'decimal' (round), 'percent' (x100 with % sign),
    'scientific' (scientific notation string)."""
    _require_numeric(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError(f"不支持的数值格式化方式：{mode}")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数")
    result = df.copy()
    series = df[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else x)
    else:
        result[column] = series.map(
            lambda x: f"{x:.{decimals}e}" if pd.notna(x) else x)
    return result


def standardize_dates(df, column, fmt):
    """Standardize date values to the given strftime format.

    Values that cannot be parsed are kept unchanged."""
    _check_column(df, column)
    try:
        pd.Timestamp("2000-01-01").strftime(fmt)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"日期格式无效：{fmt}") from exc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def string_process(df, column, mode):
    """String processing: upper/lower/title case, trim, remove spaces, filter special characters."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: func(str(v)) if pd.notna(v) else v)
    return result


def row_to_column(df, key_column, value_column, delimiter=",", connector=":",
                  prefix="", suffix=""):
    """Row-to-column aggregation.

    Rows sharing the same key are merged into one record. The merged text is
    '<key><connector><value1><delimiter><value2>...', where each value is wrapped
    with prefix and suffix. Output: single column '合并结果'.
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同")
    merged = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column] if pd.notna(v)]
        body = delimiter.join(items)
        merged.append(f"{key}{connector}{body}" if connector else body)
    return pd.DataFrame({"合并结果": merged}, columns=["合并结果"])


def column_to_row(df, columns, delimiter=",", connector="=", prefix="", suffix="",
                  quote="none", include_names=False):
    """Column-to-row (row-by-row mode).

    For each record, selected column values are wrapped with prefix/suffix and
    the quote mode ('none', 'single', 'double'), optionally prefixed with the
    field name joined by connector, then joined by delimiter.
    Output: single column '逐行结果'.
    """
    if not columns:
        raise ValueError("请至少选择一个字段")
    for column in columns:
        _check_column(df, column)
    if quote not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式：{quote}")
    left, right = _QUOTE_WRAPPERS[quote]
    lines = []
    for _, row in df.iterrows():
        items = []
        for column in columns:
            value = row[column]
            if pd.isna(value):
                continue
            text = f"{left}{prefix}{value}{suffix}{right}"
            if include_names:
                text = f"{column}{connector}{text}"
            items.append(text)
        lines.append(delimiter.join(items))
    return pd.DataFrame({"逐行结果": lines}, columns=["逐行结果"])


def zscore_normalize(df, column, new_column=None):
    """Z-score normalization; the result is stored in a new column."""
    _require_numeric(df, column)
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std()
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0 或数据不足，无法进行 Z-score 标准化")
    name = new_column or f"{column}_zscore"
    result = df.copy()
    result[name] = (series - mean) / std
    return result


def handle_outliers(df, column, method):
    """Outlier handling based on IQR bounds.

    method: 'mark' (add boolean marker column), 'median' (replace with median),
            'clip' (clip to IQR bounds), 'delete' (remove outlier records).
    """
    _require_numeric(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值处理方式：{method}")
    lower, upper, _, _ = iqr_bounds(df[column])
    series = df[column]
    mask = (series < lower) | (series > upper)
    if method == "delete":
        return df[~mask].reset_index(drop=True)
    result = df.copy()
    if method == "mark":
        result[f"{column}_异常标记"] = mask
    elif method == "median":
        result[column] = series.mask(mask, series.median())
    elif method == "clip":
        result[column] = series.clip(lower, upper)
    return result


def apply_format_rule(df, rule):
    """Apply one configured formatting rule (dict) to df and return the result.

    Rule types:
      {"type": "enum", "column", "mapping"}
      {"type": "numeric", "column", "mode", "decimals"}
      {"type": "date", "column", "fmt"}
      {"type": "string", "column", "mode"}
    Rules whose column is absent from df are skipped.
    """
    rule_type = rule.get("type")
    column = rule.get("column")
    if column not in df.columns:
        return df
    if rule_type == "enum":
        return replace_enum_values(df, column, rule["mapping"])
    if rule_type == "numeric":
        return format_numeric(df, column, rule["mode"], rule.get("decimals", 2))
    if rule_type == "date":
        return standardize_dates(df, column, rule["fmt"])
    if rule_type == "string":
        return string_process(df, column, rule["mode"])
    raise ValueError(f"未知的格式化规则类型：{rule_type}")
