"""Data transformation, formatting, cleaning and splitting operations."""

import re
import warnings
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Optional

import pandas as pd

from analysis import (
    DATE,
    NUMERICAL,
    TEXT,
    compute_iqr_bounds,
    get_numeric_series,
    infer_data_type,
    missing_mask,
    normalize_values,
    zscore_outlier_mask,
    zscore_series,
)

OUTLIER_MODES = ("mark", "replace", "clip")
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
TEXT_MARKING_MODES = ("none", "single", "double")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
SPECIAL_CHAR_PATTERN = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\s]")


def _cell_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _mark_text(text, marking):
    if marking == "single":
        return f"'{text}'"
    if marking == "double":
        return f'"{text}"'
    return text


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def _fill_with_mode(df, column):
    """Fill missing cells with the most frequent value of the column."""
    mask = missing_mask(df)[column]
    if infer_data_type(df[column]) == NUMERICAL:
        numbers = get_numeric_series(df, column)
        modes = numbers.dropna().mode()
        if modes.empty:
            raise ValueError(f"字段“{column}”没有有效数值，无法计算众数。")
        result = df.copy()
        result[column] = numbers.fillna(float(modes.iloc[0]))
        return result
    values = normalize_values(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效值，无法计算众数。")
    value = Counter(values.tolist()).most_common(1)[0][0]
    result = df.copy()
    result[column] = df[column].where(~mask, value)
    return result


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: 'mean', 'median', 'mode' or 'custom:<number>'.
    'mode' works for any field; 'mean', 'median' and 'custom' require a numerical field.
    Returns a new DataFrame with the filled column.
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    text = str(method).strip()
    lowered = text.lower()
    if lowered == "mode":
        return _fill_with_mode(df, column)

    numbers = get_numeric_series(df, column)
    if lowered == "mean":
        value = numbers.mean()
    elif lowered == "median":
        value = numbers.median()
    elif lowered.startswith("custom:"):
        raw = text[len("custom:"):].strip()
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError(f"自定义填充值必须是数字：{raw}") from exc
    else:
        raise ValueError(f"不支持的填充方式：{method}")
    if pd.isna(value):
        raise ValueError(f"字段“{column}”没有有效数值，无法计算填充值。")
    result = df.copy()
    result[column] = numbers.fillna(float(value))
    return result


def drop_missing_records(df):
    """Delete every record that contains at least one missing value."""
    mask = missing_mask(df).any(axis=1)
    return df.loc[~mask].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Outliers
# ---------------------------------------------------------------------------

def handle_outliers(df, column, mode="mark"):
    """Handle IQR outliers: 'mark' adds a flag column, 'replace' uses the
    median of normal values, 'clip' limits values to the IQR bounds."""
    if mode not in OUTLIER_MODES:
        raise ValueError("异常值处理方式无效。")
    numbers = get_numeric_series(df, column)
    _, _, lower, upper = compute_iqr_bounds(numbers)
    outlier = (numbers < lower) | (numbers > upper)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_是否异常"] = outlier.map({True: "是", False: "否"})
    elif mode == "replace":
        normal = numbers[~outlier].dropna()
        fill = float(normal.median()) if not normal.empty else float(numbers.median())
        result[column] = numbers.mask(outlier, fill)
    else:
        result[column] = numbers.clip(lower=lower, upper=upper)
    return result


def zscore_normalize(df, column, threshold):
    """Add a Z-score column and a flag column for |z| > threshold."""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    numbers = get_numeric_series(df, column)
    z = zscore_series(numbers)
    flag = zscore_outlier_mask(numbers, threshold)
    result = df.copy()
    result[f"{column}_Z分数"] = z
    result[f"{column}_Z异常"] = flag.map({True: "是", False: "否"})
    return result


# ---------------------------------------------------------------------------
# Row / column transformation
# ---------------------------------------------------------------------------

def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """Aggregate value_column per key into one row per key.

    Result cell = key + connector + items, where each item is prefix+value+suffix
    and items are joined by delimiter.
    """
    for name in (key_column, value_column):
        if name not in df.columns:
            raise KeyError(f"字段不存在：{name}")
    if key_column == value_column:
        raise ValueError("聚合键与值字段不能是同一个字段。")
    valid = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    records = []
    for key, group in valid.groupby(key_column, sort=False):
        items = [f"{prefix}{_cell_text(v)}{suffix}" for v in group[value_column]]
        records.append({
            key_column: key,
            "合并结果": f"{_cell_text(key)}{connector}{delimiter.join(items)}",
        })
    return pd.DataFrame(records, columns=[key_column, "合并结果"])


def column_to_row(df, text_marking="none", connector="", prefix="", suffix="", key_column=None):
    """Convert each record into one comma-separated text (row-by-row mode).

    Items are joined with a comma. If key_column is given, the result is
    key + connector + items.
    """
    if text_marking not in TEXT_MARKING_MODES:
        raise ValueError("文本标记方式无效。")
    if key_column is not None and key_column not in df.columns:
        raise KeyError(f"字段不存在：{key_column}")
    value_columns = [c for c in df.columns if c != key_column]
    if not value_columns:
        raise ValueError("没有可转换的字段。")
    results = []
    for _, row in df.iterrows():
        items = []
        for column in value_columns:
            value = row[column]
            if _is_missing(value):
                continue
            text = _mark_text(_cell_text(value), text_marking)
            items.append(f"{prefix}{text}{suffix}")
        joined = ",".join(items)
        if key_column is not None:
            joined = f"{_cell_text(row[key_column])}{connector}{joined}"
        results.append(joined)
    return pd.DataFrame({"转换结果": results})


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def apply_value_mapping(df, column, mapping):
    """Replace enumerated values using a {original: replacement} dictionary."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = df.copy()
    result[column] = df[column].map(
        lambda v: mapping.get(_cell_text(v), v) if not _is_missing(v) else v
    )
    return result


def format_numeric(df, column, mode="decimal", decimal_places=2):
    """Numerical formatting: decimal places, percentage or scientific notation."""
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式化方式无效。")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须是 0 到 10 之间的整数。")
    numbers = get_numeric_series(df, column)
    result = df.copy()
    if mode == "decimal":
        result[column] = numbers.round(decimal_places)
    elif mode == "percent":
        result[column] = numbers.map(
            lambda v: f"{v * 100:.{decimal_places}f}%" if pd.notna(v) else None
        )
    else:
        result[column] = numbers.map(
            lambda v: f"{v:.{decimal_places}e}" if pd.notna(v) else None
        )
    return result


def standardize_dates(df, column, include_time=False):
    """Standardize date values to ISO 8601 (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    fmt = DATE_FORMATS["datetime" if include_time else "date"]
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")

    def convert(value):
        if not isinstance(value, str):
            return value
        if mode == "upper":
            return value.upper()
        if mode == "lower":
            return value.lower()
        if mode == "title":
            return value.title()
        if mode == "trim":
            return value.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", value)
        return SPECIAL_CHAR_PATTERN.sub("", value)

    result = df.copy()
    result[column] = df[column].map(convert)
    return result


@dataclass
class FormattingRule:
    """Formatting rules applied during export or formatting operations."""
    decimal_places: Optional[int] = None
    numeric_mode: str = "decimal"
    date_format: str = "date"          # 'date' or 'datetime' (ISO 8601)
    string_mode: Optional[str] = None
    value_mappings: Dict[str, Dict[str, str]] = field(default_factory=dict)


def apply_formatting_rule(df, rule):
    """Apply a FormattingRule to every applicable field of df."""
    result = df.copy()
    for column in list(df.columns):
        data_type = infer_data_type(df[column])
        if data_type == NUMERICAL and rule.decimal_places is not None:
            result = format_numeric(result, column, rule.numeric_mode, rule.decimal_places)
        elif data_type == DATE:
            result = standardize_dates(result, column, include_time=(rule.date_format == "datetime"))
        elif data_type == TEXT and rule.string_mode:
            result = process_strings(result, column, rule.string_mode)
    for column, mapping in rule.value_mappings.items():
        if mapping and column in result.columns:
            result = apply_value_mapping(result, column, mapping)
    return result


# ---------------------------------------------------------------------------
# Splitting
# ---------------------------------------------------------------------------

def split_by_field(df, field_name):
    """Split the dataset by the values of a field.

    Returns {value_text: DataFrame} in order of first appearance.
    """
    if field_name not in df.columns:
        raise KeyError(f"字段不存在：{field_name}")
    valid = df.dropna(subset=[field_name])
    groups = {}
    for value, group in valid.groupby(field_name, sort=False):
        groups[_cell_text(value)] = group.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效取值。")
    return groups
