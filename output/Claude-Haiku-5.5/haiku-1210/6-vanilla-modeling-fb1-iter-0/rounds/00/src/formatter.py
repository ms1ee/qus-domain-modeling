"""Data formatting: enumerated value mapping, numeric/date/string formatting and rule application."""
import os
import warnings

import pandas as pd

from utils import CATEGORICAL_TYPE, DATE_TYPE, NUMERIC_TYPE, infer_data_type, to_numeric_series

ISO_DATE_FORMAT = "%Y-%m-%d"
STRING_MODES = ("upper", "lower", "title", "strip", "filter")


def _normalize_key(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def load_mapping_table(file_path: str) -> dict:
    """Load a key-value mapping table. The first row is the header; column 1 holds original values,
    column 2 holds replacement values."""
    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".csv":
        try:
            frame = pd.read_csv(file_path, dtype=str, encoding="utf-8")
        except UnicodeDecodeError:
            frame = pd.read_csv(file_path, dtype=str, encoding="gbk")
    else:
        frame = pd.read_excel(file_path, dtype=str)
    if frame.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值与新值。")
    mapping = {}
    for key, value in zip(frame.iloc[:, 0], frame.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """Replace enumerated values of a field according to the mapping table."""
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(_normalize_key(value), value)

    result[column] = result[column].map(_map)
    return result


def format_numeric(df: pd.DataFrame, columns: list, decimal_places: int = 2,
                   percentage: bool = False, scientific: bool = False) -> pd.DataFrame:
    """Format numeric fields by decimal places, as percentage, or in scientific notation."""
    if percentage and scientific:
        raise ValueError("百分比与科学计数法不能同时使用。")
    result = df.copy()
    for column in columns:
        values = to_numeric_series(result[column])
        if percentage:
            result[column] = values.map(
                lambda x: x if pd.isna(x) else f"{x * 100:.{decimal_places}f}%")
        elif scientific:
            result[column] = values.map(
                lambda x: x if pd.isna(x) else f"{x:.{decimal_places}e}")
        else:
            result[column] = values.round(decimal_places)
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "ISO") -> pd.DataFrame:
    """Standardize date values. 'ISO' means ISO 8601 date (YYYY-MM-DD); otherwise a strftime pattern."""
    fmt = ISO_DATE_FORMAT if date_format.upper() == "ISO" else date_format
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: upper / lower / title (case), strip (remove spaces), filter (remove special characters)."""
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理方式。")
    result = df.copy()
    series = result[column].astype(object)
    mask = series.notna()
    text = series[mask].astype(str)
    if mode == "upper":
        text = text.str.upper()
    elif mode == "lower":
        text = text.str.lower()
    elif mode == "title":
        text = text.str.title()
    elif mode == "strip":
        text = text.str.replace(r"\s+", "", regex=True)
    else:
        text = text.str.replace(r"[^\w]", "", regex=True)
    result[column] = series
    result.loc[mask, column] = text
    return result


def apply_formatting_rule(df: pd.DataFrame, rule) -> pd.DataFrame:
    """Apply a FormattingRule to all applicable fields of the dataset."""
    result = df.copy()
    types = {column: infer_data_type(df[column]) for column in df.columns}
    for column in df.columns:
        kind = types[column]
        if kind == NUMERIC_TYPE and (rule.decimal_places is not None or rule.percentage or rule.scientific_notation):
            decimals = rule.decimal_places if rule.decimal_places is not None else 2
            result = format_numeric(result, [column], decimals, rule.percentage, rule.scientific_notation)
        elif kind == DATE_TYPE and rule.date_format:
            result = standardize_dates(result, column, rule.date_format)
        elif kind == CATEGORICAL_TYPE and rule.string_processing_mode:
            result = process_strings(result, column, rule.string_processing_mode)
    return result
