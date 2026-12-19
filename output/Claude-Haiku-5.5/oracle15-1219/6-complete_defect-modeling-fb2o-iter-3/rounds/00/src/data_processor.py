"""Data formatting and content cleaning operations."""

import os
import re
import warnings
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from analysis import iqr_bounds, is_numeric_series
from data_import import CATEGORICAL, DATE, NUMERICAL, detect_column_type

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip_spaces", "filter_special")
OUTLIER_MODES = ("mark", "clip", "median")


@dataclass
class FormattingRule:
    decimal_places: Optional[int] = None
    number_format: Optional[str] = None
    date_format: Optional[str] = None
    string_processing_mode: Optional[str] = None
    mapping: Optional[dict] = None


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """Fill missing values of `column`. method: mean, median, mode, ffill, bfill, zero."""
    _require_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    result = df.copy()
    series = result[column]
    numeric = is_numeric_series(series)
    if method in ("mean", "median"):
        if not numeric:
            raise ValueError("均值/中位数填充仅适用于数值字段。")
        fill_value = series.mean() if method == "mean" else series.median()
        result[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数（全部为缺失值）。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    else:
        result[column] = series.fillna(0 if numeric else "")
    return result


def drop_missing_values(df, column=None) -> pd.DataFrame:
    """Delete records containing missing values (any field, or a specific field)."""
    if column is None:
        return df.dropna().copy()
    _require_column(df, column)
    return df.dropna(subset=[column]).copy()


def missing_value_statistics(df) -> dict:
    """Missing value statistics by field and by record."""
    total = len(df)
    counts = df.isna().sum()
    field_stats = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": [int(c) for c in counts.values],
        "缺失比例": [(int(c) / total if total else 0.0) for c in counts.values],
    })
    row_missing = df.isna().any(axis=1)
    records_with_missing = int(row_missing.sum())
    return {
        "field_stats": field_stats,
        "total_records": total,
        "records_with_missing": records_with_missing,
        "record_missing_ratio": (records_with_missing / total if total else 0.0),
    }


# ---------------------------------------------------------------- outliers

def handle_outliers(df, column, mode) -> pd.DataFrame:
    """Handle IQR outliers. mode: mark (add flag column), clip (to IQR bounds), median."""
    _require_column(df, column)
    if mode not in OUTLIER_MODES:
        raise ValueError(f"不支持的异常值处理方式：{mode}")
    if not is_numeric_series(df[column]):
        raise ValueError("异常值处理仅适用于数值字段。")
    lower, upper = iqr_bounds(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_异常标记"] = mask
    elif mode == "clip":
        result[column] = values.clip(lower=lower, upper=upper)
    else:
        normal = values[~mask]
        replacement = normal.median() if not normal.empty else values.median()
        result[column] = values.mask(mask, replacement)
    return result


# ---------------------------------------------------------------- formatting

def replace_enum_values(df, column, mapping: dict) -> pd.DataFrame:
    """Replace enumerated values according to a key-value mapping."""
    _require_column(df, column)
    if not mapping:
        raise ValueError("映射表为空，无法执行替换。")

    def lookup(value):
        if pd.isna(value):
            return value
        candidates = [value, str(value)]
        if isinstance(value, float) and value.is_integer():
            candidates.append(str(int(value)))
        for candidate in candidates:
            try:
                if candidate in mapping:
                    return mapping[candidate]
            except TypeError:
                continue
        return value

    result = df.copy()
    result[column] = result[column].map(lookup)
    return result


def load_mapping_table(file_path) -> dict:
    """Load a mapping table: first column is the original value, second the new value."""
    if not file_path or not os.path.isfile(file_path):
        raise ValueError("映射表文件不存在，请检查路径。")
    extension = os.path.splitext(file_path)[1].lower()
    try:
        if extension == ".csv":
            table = pd.read_csv(file_path, dtype=str)
        elif extension in (".xlsx", ".xls"):
            table = pd.read_excel(file_path, dtype=str)
        else:
            raise ValueError("映射表仅支持 .xlsx / .xls / .csv 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"映射表读取失败：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    table = table.iloc[:, :2].dropna(subset=[table.columns[0]])
    mapping = {}
    for old_value, new_value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        mapping[old_value] = "" if pd.isna(new_value) else new_value
    if not mapping:
        raise ValueError("映射表中没有有效的规则。")
    return mapping


def format_numeric(df, column, decimal_places=2, number_format="decimal") -> pd.DataFrame:
    """Numeric formatting: decimal (rounding), percent, or scientific notation."""
    _require_column(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{number_format}")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0-10 之间的整数。")
    if not is_numeric_series(df[column]):
        raise ValueError("数值格式化仅适用于数值字段。")
    values = pd.to_numeric(df[column], errors="coerce")
    result = df.copy()
    if number_format == "decimal":
        result[column] = values.round(decimal_places)
    elif number_format == "percent":
        result[column] = values.map(
            lambda v: None if pd.isna(v) else f"{v * 100:.{decimal_places}f}%")
    else:
        result[column] = values.map(
            lambda v: None if pd.isna(v) else f"{v:.{decimal_places}e}")
    return result


def _validate_date_format(date_format):
    try:
        sample = pd.Timestamp(2024, 1, 2).strftime(date_format)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"日期格式无效：{date_format}") from exc
    if not sample:
        raise ValueError(f"日期格式无效：{date_format}")


def standardize_dates(df, column, date_format="%Y-%m-%d") -> pd.DataFrame:
    """Standardize date values to a given format; unparseable values are kept."""
    _require_column(df, column)
    _validate_date_format(date_format)
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df, column, mode) -> pd.DataFrame:
    """String processing: upper, lower, title, strip_spaces, filter_special."""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    transforms = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "strip_spaces": lambda t: re.sub(r"\s+", "", t),
        "filter_special": lambda t: re.sub(r"[^\w\s]", "", t),
    }
    func = transforms[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def apply_formatting_rule(df, rule) -> pd.DataFrame:
    """Apply a FormattingRule to all suitable columns of df."""
    result = df.copy()
    if rule is None:
        return result
    for column in list(result.columns):
        if rule.mapping:
            result[column] = result[column].replace(rule.mapping)
        column_type = detect_column_type(result[column])
        if column_type == NUMERICAL:
            if rule.decimal_places is not None or rule.number_format:
                places = rule.decimal_places if rule.decimal_places is not None else 2
                result = format_numeric(result, column, places, rule.number_format or "decimal")
        elif column_type == DATE:
            if rule.date_format:
                result = standardize_dates(result, column, rule.date_format)
        elif column_type == CATEGORICAL:
            if rule.string_processing_mode:
                result = process_strings(result, column, rule.string_processing_mode)
    return result
