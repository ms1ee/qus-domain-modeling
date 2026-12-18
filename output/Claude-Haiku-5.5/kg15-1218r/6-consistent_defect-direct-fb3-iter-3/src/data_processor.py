"""Data preprocessing: missing values, outliers, formatting and row/column transforms.

Interface:
    handle_missing_values_fill(df, column, method) -> DataFrame
"""
import re

import numpy as np
import pandas as pd

from analysis import iqr_bounds, require_numeric, to_numeric_series

FILL_METHODS = ("mean", "median", "mode")
OUTLIER_ACTIONS = ("mark", "clip", "nan", "remove")
FORMAT_MODES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
QUOTE_MARKS = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _numeric_column(df, column):
    """Return the column as a numeric float Series, or raise a Chinese error."""
    _check_column(df, column)
    numeric = to_numeric_series(df[column])
    if numeric is None:
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return numeric


def _first_mode(valid):
    """Most frequent value; ties are broken by first occurrence in the data."""
    if valid.empty:
        return np.nan
    counts = valid.value_counts()
    top = counts.max()
    for v in valid.values:
        if counts.get(v) == top:
            return v
    return np.nan


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method:
      - 'mode': most frequent value; works for any field type (numeric or text).
      - 'mean' / 'median': numerical fields only.
      - any other value: treated as a custom numeric fill value (e.g. "0" or "-1.5").
    Returns a new DataFrame; the input is not modified.
    """
    _check_column(df, column)
    result = df.copy()
    series = df[column]

    if isinstance(method, str) and method.strip().lower() == "mode":
        valid = series.dropna()
        if valid.empty:
            raise ValueError(f"字段 '{column}' 没有有效值，无法计算众数。")
        value = _first_mode(valid)
        result[column] = series.fillna(value)
        return result

    numeric = _numeric_column(df, column)

    if isinstance(method, str) and method.strip().lower() in FILL_METHODS:
        key = method.strip().lower()
        valid = numeric.dropna()
        if key == "mean":
            value = valid.mean()
        else:
            value = valid.median()
    else:
        try:
            value = float(method)
        except (TypeError, ValueError):
            raise ValueError(f"无效的填充方式或自定义值：{method}")
        if not np.isfinite(value):
            raise ValueError("自定义填充值必须为有限数值。")

    result[column] = numeric.fillna(value)
    return result


def missing_summary(df):
    """Record-level missing value statistics."""
    total = int(len(df))
    missing_rows = int(df.isna().any(axis=1).sum())
    return {
        "总记录数": total,
        "含缺失值记录数": missing_rows,
        "含缺失值记录比例": (missing_rows / total) if total else 0.0,
        "完整记录数": total - missing_rows,
    }


def delete_missing(df, columns=None):
    """Delete records containing missing values (in `columns`, or all columns)."""
    if columns:
        for c in columns:
            _check_column(df, c)
    return df.dropna(subset=columns).reset_index(drop=True)


def zscore_outliers(df, column, threshold):
    """Add Z-score normalized values and mark records with |z| > threshold."""
    s = _numeric_column(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    mu = s.mean()
    sd = s.std(ddof=0)
    if pd.notna(sd) and sd > 0:
        z = (s - mu) / sd
    else:
        z = pd.Series(0.0, index=s.index)
    result = df.copy()
    result[f"{column}_zscore"] = z.round(4)
    result[f"{column}_zoutlier"] = (z.abs() > threshold).fillna(False)
    return result


def handle_outliers(df, column, action):
    """Handle IQR outliers: mark / clip / nan / remove."""
    s = _numeric_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    lower, upper = iqr_bounds(s)
    mask = ((s < lower) | (s > upper)).fillna(False)

    if action == "mark":
        result = df.copy()
        result[f"{column}_is_outlier"] = mask.values
    elif action == "clip":
        result = df.copy()
        result[column] = s.clip(lower, upper)
    elif action == "nan":
        result = df.copy()
        result[column] = s.mask(mask.values, np.nan)
    else:
        result = df[~mask.values].reset_index(drop=True)
    return result


def parse_mapping(text):
    """Parse a mapping string such as 'a=1,b=2' into a dict."""
    mapping = {}
    for item in re.split(r"[,;，；]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射项格式错误：'{item}'，应为 key=value 形式。")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射项缺少键：'{item}'。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则不能为空。")
    return mapping


def replace_enum(df, column, mapping):
    """Replace enumerated values according to a key=value mapping."""
    _check_column(df, column)
    result = df.copy()
    result[column] = df[column].map(
        lambda v: mapping.get(str(v), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df, column, decimals=2, mode="fixed"):
    """Format numerical values as text: fixed decimals, percentage or scientific notation."""
    numeric = _numeric_column(df, column)
    if mode not in FORMAT_MODES:
        raise ValueError("数值格式化方式无效。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")

    def fmt(x):
        if pd.isna(x):
            return None
        if mode == "fixed":
            return f"{x:.{decimals}f}"
        if mode == "percent":
            return f"{x * 100:.{decimals}f}%"
        return f"{x:.{decimals}e}"

    result = df.copy()
    result[column] = numeric.map(fmt)
    return result


def standardize_dates(df, column):
    """Standardize date values to ISO 8601 (YYYY-MM-DD). Unparseable values are kept."""
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_datetime64_any_dtype(series):
        raise ValueError("数值型字段不能进行日期标准化。")
    parsed = pd.to_datetime(series, errors="coerce")
    out = series.astype(object).copy()
    mask = parsed.notna()
    if mask.any():
        out[mask] = parsed[mask].dt.strftime("%Y-%m-%d").values
    result = df.copy()
    result[column] = out
    return result


def _filter_special(text):
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", text)


def process_strings(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "trim": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": _filter_special,
    }
    if mode not in funcs:
        raise ValueError("字符串处理方式无效。")
    func = funcs[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def _mark(text, text_mark):
    if text_mark not in QUOTE_MARKS:
        raise ValueError("文本标记方式无效。")
    left, right = QUOTE_MARKS[text_mark]
    return f"{left}{text}{right}"


def row_to_column(df, key_column, value_column, delimiter=",", connector="",
                  prefix="", suffix=""):
    """Row-to-column conversion: aggregate value_column per key_column.

    Values in each group are wrapped with prefix/suffix and joined by
    delimiter + connector (connector is an optional intermediate string).
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    sep = delimiter + connector
    rows = []
    for key, group in df.groupby(key_column, sort=False):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column] if pd.notna(v)]
        rows.append({key_column: key, value_column: sep.join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df, columns, text_mark="none", prefix="", suffix="", connector=""):
    """Column-to-row conversion (row-by-row mode). The delimiter is always a comma.

    Each row becomes one text string; values are optionally quoted with
    single/double quotes, wrapped by prefix/suffix, and joined by ',' + connector.
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for c in columns:
        _check_column(df, c)
    sep = "," + connector
    texts = []
    for _, row in df[columns].iterrows():
        items = [
            _mark(f"{prefix}{row[c]}{suffix}", text_mark)
            for c in columns if pd.notna(row[c])
        ]
        texts.append(sep.join(items))
    return pd.DataFrame({"行文本": texts})
