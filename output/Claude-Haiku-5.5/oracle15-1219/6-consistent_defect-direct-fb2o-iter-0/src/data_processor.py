"""Data format operations, cleaning operations and formatting rules."""

import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

from analysis import get_outlier_mask_iqr, zscore_series

QUOTE_MARKS = {"none": "", "single": "'", "double": '"'}
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
NUMERIC_MODES = ("fixed", "percent", "scientific")


# ---------------------------------------------------------------------------
# Row-column transformation
# ---------------------------------------------------------------------------

def _join_items(items, delimiter, connector):
    """Join items by the delimiter, optionally followed by an intermediate connector."""
    return (delimiter + connector).join(items)


def _render(value, prefix="", suffix="", mark_char=""):
    text = "" if pd.isna(value) else str(value)
    return f"{prefix}{mark_char}{text}{mark_char}{suffix}"


def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """Aggregate value_column per key_column into one delimited string per key."""
    if key_column not in df.columns or value_column not in df.columns:
        raise ValueError("所选字段不存在。")
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    data = df[[key_column, value_column]].dropna(subset=[key_column])
    grouped = data.groupby(key_column, sort=False)[value_column]
    combined = grouped.apply(
        lambda series: _join_items(
            [_render(v, prefix, suffix) for v in series if not pd.isna(v)],
            delimiter,
            connector,
        )
    )
    return combined.reset_index()


def column_to_row(df, columns, connector="", prefix="", suffix="", mark="none"):
    """Generate one text line per record from the selected columns (comma delimited)."""
    if mark not in QUOTE_MARKS:
        raise ValueError("文本标记方式必须为 none、single 或 double。")
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        if column not in df.columns:
            raise ValueError(f"字段不存在：{column}")
    mark_char = QUOTE_MARKS[mark]
    lines = []
    for _, row in df[columns].iterrows():
        items = [_render(v, prefix, suffix, mark_char) for v in row.tolist()]
        lines.append(_join_items(items, ",", connector))
    return pd.DataFrame({"row_text": lines})


# ---------------------------------------------------------------------------
# Data formatting
# ---------------------------------------------------------------------------

def parse_mapping_text(text):
    """Parse interactively entered key=value pairs separated by comma, semicolon or newline."""
    mapping = {}
    for part in re.split(r"[,;，；\n]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误：『{part}』，应为 key=value 形式。")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射格式错误：『{part}』的键不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射内容不能为空。")
    return mapping


def replace_enum_values(df, column, mapping):
    """Replace enumerated values using the mapping; unmatched values are kept."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    text_map = {str(key): value for key, value in mapping.items()}
    result = df.copy()
    result[column] = result[column].apply(
        lambda v: v if pd.isna(v) else text_map.get(str(v), v)
    )
    return result


def format_numeric(df, column, decimals=2, mode="fixed"):
    """Numerical formatting: fixed decimals, percentage or scientific notation."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not ptypes.is_numeric_dtype(df[column]) or ptypes.is_bool_dtype(df[column]):
        raise ValueError("数值格式化仅适用于数值字段。")
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式化方式必须为 fixed、percent 或 scientific。")
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")

    def _format(value):
        if pd.isna(value):
            return value
        number = float(value)
        if mode == "fixed":
            return round(number, decimals)
        if mode == "percent":
            return f"{number * 100:.{decimals}f}%"
        return f"{number:.{decimals}e}"

    result = df.copy()
    result[column] = df[column].map(_format)
    return result


def standardize_dates(df, column, input_format=None):
    """Convert a date field to ISO 8601 text (YYYY-MM-DD, or with time if present)."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if ptypes.is_datetime64_any_dtype(series):
            parsed = series
        elif input_format:
            parsed = pd.to_datetime(series, format=input_format, errors="coerce")
        else:
            parsed = pd.to_datetime(series, errors="coerce")
    valid = parsed.dropna()
    has_time = bool(len(valid) and (valid != valid.dt.normalize()).any())
    pattern = "%Y-%m-%dT%H:%M:%S" if has_time else "%Y-%m-%d"
    formatted = parsed.dt.strftime(pattern)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df, column, mode):
    """String processing: case conversion, space removal or special character filtering."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")

    def _process(value):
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
        return re.sub(r"[^\w\s]", "", text)

    result = df.copy()
    result[column] = df[column].map(_process)
    return result


def apply_format_config(df, config):
    """Apply configured formatting rules to a DataFrame (used during export)."""
    result = df.copy()
    for column, mapping in config.get("enum", {}).items():
        if column in result.columns:
            result = replace_enum_values(result, column, mapping)
    for column, options in config.get("numeric", {}).items():
        if column in result.columns and ptypes.is_numeric_dtype(result[column]):
            result = format_numeric(result, column, options["decimals"], options["mode"])
    for column, input_format in config.get("date", {}).items():
        if column in result.columns:
            result = standardize_dates(result, column, input_format)
    for column, mode in config.get("string", {}).items():
        if column in result.columns:
            result = process_strings(result, column, mode)
    return result


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def missing_record_stats(df):
    """Missing value statistics on the record dimension only."""
    total = int(len(df))
    with_missing = int(df.isna().any(axis=1).sum())
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": total - with_missing,
        "missing_record_ratio": (with_missing / total) if total else 0.0,
    }


def delete_missing_rows(df):
    """Delete records that contain any missing value."""
    return df.dropna().reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a field.

    method:
      'mode'            -> most frequent value; applicable to any field (categorical or numerical)
      'mean', 'median'  -> numerical fields only
      'custom:<value>'  -> numerical fields only
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    is_numeric = ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)
    method = str(method).strip()

    if method == "mode":
        modes = series.mode()
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        value = modes.iloc[0]
    elif method in ("mean", "median"):
        if not is_numeric:
            raise ValueError("均值与中位数填充仅适用于数值字段。")
        value = series.mean() if method == "mean" else series.median()
    elif method.startswith("custom:"):
        if not is_numeric:
            raise ValueError("自定义值填充仅适用于数值字段。")
        raw = method[len("custom:"):].strip()
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值。") from exc
    else:
        raise ValueError("不支持的填充方式，可选：mean、median、mode、custom:<值>。")

    if pd.isna(value):
        raise ValueError("无法计算填充值（字段可能全部为缺失）。")
    if hasattr(value, "item"):
        value = value.item()
    result = df.copy()
    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------------------
# Outliers
# ---------------------------------------------------------------------------

def _replacement_value(series, mask):
    normal = series[~mask].dropna()
    if normal.empty:
        return None
    return float(normal.median())


def handle_iqr_outliers(df, column, action="mark"):
    """Mark (column_iqr_outlier) or replace (with median of normal values) IQR outliers."""
    mask = get_outlier_mask_iqr(df, column)
    result = df.copy()
    if action == "mark":
        result[f"{column}_iqr_outlier"] = mask
    elif action == "replace":
        value = _replacement_value(df[column], mask)
        if value is not None:
            result.loc[mask, column] = value
    else:
        raise ValueError("异常值处理方式必须为 mark 或 replace。")
    return result


def zscore_transform(df, column, threshold, action="mark"):
    """Add a Z-score column; mark or replace values whose |z| exceeds the threshold."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not ptypes.is_numeric_dtype(df[column]) or ptypes.is_bool_dtype(df[column]):
        raise ValueError("Z-score 转换仅适用于数值字段。")
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    if action not in ("mark", "replace"):
        raise ValueError("异常值处理方式必须为 mark 或 replace。")
    result = df.copy()
    z_values = zscore_series(df[column])
    outlier = z_values.abs() > threshold
    outlier = outlier.fillna(False).astype(bool)
    result[f"{column}_zscore"] = z_values
    if action == "mark":
        result[f"{column}_zscore_outlier"] = outlier
    else:
        value = _replacement_value(df[column], outlier)
        if value is not None:
            result.loc[outlier, column] = value
    return result
