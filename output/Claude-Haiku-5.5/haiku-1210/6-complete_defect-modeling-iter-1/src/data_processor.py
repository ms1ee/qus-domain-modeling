"""Data format operations (row/column transformation, enum replacement, numeric/date/string
formatting) and content cleaning (missing values, Z-score normalization, outlier handling)."""

import os
import re
import warnings
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import pandas as pd
from pandas.api import types as ptypes

from src.analysis import compute_iqr_bounds
from src.data_io import (FIELD_TYPE_CATEGORICAL, FIELD_TYPE_DATE,
                         FIELD_TYPE_NUMERICAL, get_field_types)

NUMBER_FORMATS = ("decimal", "percentage", "scientific")
STRING_MODES = ("caseConversion", "spaceRemoval", "specialCharFiltering")
CASE_OPTIONS = ("upper", "lower", "title")
TEXT_MARKINGS = ("singleQuote", "doubleQuote", "none")
MISSING_FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill")
CONSTANT_PREFIX = "constant:"
OUTLIER_HANDLING = ("mark", "replace")
MARK_COLUMN_SUFFIX = "_是否异常"
ZSCORE_SUFFIX = "_zscore"


class DataProcessingError(ValueError):
    """Raised for invalid processing parameters or data."""


@dataclass
class FormattingRule:
    """Formatting configuration applied to fields (also used during export)."""
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "%Y-%m-%d"
    string_mode: Optional[str] = None
    string_case: str = "upper"


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise DataProcessingError(f"字段 '{column}' 不存在。")


def _to_text(value) -> str:
    return "" if pd.isna(value) else str(value)


def _parse_constant(text: str, series: pd.Series):
    if ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series):
        try:
            return float(text)
        except ValueError as exc:
            raise DataProcessingError("数值字段的填充常量必须为数字。") from exc
    return text


# ---------------------------------------------------------------- cleaning

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of a column.

    method: "mean", "median", "mode", "ffill", "bfill", or "constant:<value>".
    Returns a new DataFrame with the filled column.
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    method = str(method).strip()
    if method.startswith(CONSTANT_PREFIX):
        constant = method[len(CONSTANT_PREFIX):]
        if constant == "":
            raise DataProcessingError("请提供填充常量值。")
        result[column] = series.fillna(_parse_constant(constant, series))
        return result
    if method in ("mean", "median"):
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.notna().sum() == 0:
            raise DataProcessingError(f"字段 '{column}' 不包含可计算的数值，无法填充。")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        result[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise DataProcessingError(f"字段 '{column}' 没有可用的众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    else:
        raise DataProcessingError(f"不支持的填充方法：{method}")
    return result


def delete_missing_values(df: pd.DataFrame, columns: Optional[List[str]] = None) -> pd.DataFrame:
    """Delete records with missing values in the given columns (all columns if None)."""
    if columns:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns or None).reset_index(drop=True)


def missing_value_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Missing value statistics by field and by record."""
    total = len(df)
    by_field = pd.DataFrame({
        "字段名": [str(col) for col in df.columns],
        "缺失数量": [int(df[col].isna().sum()) for col in df.columns],
    })
    by_field["缺失比例"] = [round(count / total, 4) if total else 0.0
                           for count in by_field["缺失数量"]]
    row_missing = df.isna().any(axis=1)
    by_record = pd.DataFrame([
        {"统计项": "总记录数", "数值": total},
        {"统计项": "含缺失值的记录数", "数值": int(row_missing.sum())},
        {"统计项": "完整记录数", "数值": int((~row_missing).sum())},
        {"统计项": "含缺失值记录比例", "数值": round(float(row_missing.mean()), 4) if total else 0.0},
    ])
    return by_field, by_record


def zscore_normalize(df: pd.DataFrame, column: str, new_column: Optional[str] = None) -> pd.DataFrame:
    """Add a Z-score normalized column."""
    _check_column(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    values = numeric.dropna()
    if values.empty:
        raise DataProcessingError(f"字段 '{column}' 没有可用的数值数据。")
    mean = float(values.mean())
    std = float(values.std())
    result = df.copy()
    name = new_column or f"{column}{ZSCORE_SUFFIX}"
    if std and not pd.isna(std):
        result[name] = (numeric - mean) / std
    else:
        result[name] = numeric * 0.0
    return result


def handle_outliers(df: pd.DataFrame, column: str, handling: str = "mark") -> pd.DataFrame:
    """Handle IQR outliers: 'mark' adds a flag column, 'replace' clips to IQR bounds."""
    _check_column(df, column)
    if handling not in OUTLIER_HANDLING:
        raise DataProcessingError("异常值处理方式仅支持 mark 或 replace。")
    original = df[column]
    numeric = pd.to_numeric(original, errors="coerce")
    _, _, _, lower, upper = compute_iqr_bounds(numeric)
    outlier_flags = [bool(v) for v in ((numeric < lower) | (numeric > upper)).fillna(False)]
    result = df.copy()
    if handling == "mark":
        result[f"{column}{MARK_COLUMN_SUFFIX}"] = ["是" if flag else "否" for flag in outlier_flags]
    else:
        values = []
        for number, original_value in zip(numeric, original):
            if pd.isna(number):
                values.append(original_value)
            elif number > upper:
                values.append(upper)
            elif number < lower:
                values.append(lower)
            else:
                values.append(number)
        result[column] = values
    return result


# ---------------------------------------------------------------- transformation

def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  delimiter: str = ";", connector: str = "",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Aggregate rows by key: values of each key are merged into one cell.

    Each value becomes prefix + value + suffix; values are joined by delimiter.
    If connector is non-empty, the result is "key<connector>merged values".
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if not delimiter:
        raise DataProcessingError("分隔符不能为空。")
    result_column = f"{value_column}合并结果"
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{_to_text(v)}{suffix}" for v in group[value_column]]
        merged = delimiter.join(items)
        text = f"{_to_text(key)}{connector}{merged}" if connector else merged
        rows.append({key_column: key, result_column: text})
    return pd.DataFrame(rows, columns=[key_column, result_column])


def _apply_marking(text: str, mode: str) -> str:
    if mode == "singleQuote":
        return f"'{text}'"
    if mode == "doubleQuote":
        return f'"{text}"'
    return text


def column_to_row(df: pd.DataFrame, value_columns: List[str], delimiter: str = ";",
                  connector: str = "", prefix: str = "", suffix: str = "",
                  text_marking: str = "none") -> pd.DataFrame:
    """Row-by-row conversion: each row becomes one text record.

    Each selected column contributes "column<connector>marked(prefix+value+suffix)",
    and the items are joined by delimiter.
    """
    if not value_columns:
        raise DataProcessingError("请至少选择一个转换字段。")
    for col in value_columns:
        _check_column(df, col)
    if text_marking not in TEXT_MARKINGS:
        raise DataProcessingError("文本标记方式不正确。")
    if not delimiter:
        raise DataProcessingError("分隔符不能为空。")
    rows = []
    for position, (_, row) in enumerate(df[value_columns].iterrows(), start=1):
        items = []
        for col in value_columns:
            text = _apply_marking(f"{prefix}{_to_text(row[col])}{suffix}", text_marking)
            items.append(f"{col}{connector}{text}" if connector else text)
        rows.append({"行号": position, "转换结果": delimiter.join(items)})
    return pd.DataFrame(rows, columns=["行号", "转换结果"])


def load_mapping_table(file_path: str) -> Dict[str, str]:
    """Load an enumeration mapping table: first column = original value, second = replacement."""
    if not os.path.isfile(file_path):
        raise DataProcessingError("映射表文件不存在，请检查路径。")
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext in (".xlsx", ".xls"):
            table = pd.read_excel(file_path, header=None, dtype=object)
        elif ext == ".csv":
            table = pd.read_csv(file_path, header=None, dtype=object, encoding="utf-8-sig")
        else:
            raise DataProcessingError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    except DataProcessingError:
        raise
    except Exception as exc:
        raise DataProcessingError(f"读取映射表失败：{exc}") from exc
    if table.shape[1] < 2:
        raise DataProcessingError("映射表至少需要两列（原值、替换值）。")
    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise DataProcessingError("映射表中没有有效的映射条目。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key-value mapping."""
    _check_column(df, column)
    if not mapping:
        raise DataProcessingError("映射表为空。")
    result = df.copy()
    result[column] = [mapping.get(str(v).strip(), v) if pd.notna(v) else v
                      for v in result[column]]
    return result


# ---------------------------------------------------------------- formatting

def format_numeric(df: pd.DataFrame, column: str, decimal_places: int = 2,
                   number_format: str = "decimal") -> pd.DataFrame:
    """Format numeric values as decimal, percentage or scientific notation.

    Values that cannot be parsed as numbers are kept unchanged.
    """
    _check_column(df, column)
    if number_format not in NUMBER_FORMATS:
        raise DataProcessingError("数值格式仅支持 decimal、percentage 或 scientific。")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise DataProcessingError("小数位数必须为 0 到 10 之间的整数。")
    result = df.copy()
    original = result[column]
    numeric = pd.to_numeric(original, errors="coerce")
    if number_format == "decimal":
        formatter = lambda v: round(v, decimal_places)
    elif number_format == "percentage":
        formatter = lambda v: f"{v * 100:.{decimal_places}f}%"
    else:
        formatter = lambda v: f"{v:.{decimal_places}e}"
    result[column] = [formatter(float(n)) if pd.notna(n) else o
                      for n, o in zip(numeric, original)]
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """Parse dates and output them in a unified format. Unparseable values are kept."""
    _check_column(df, column)
    if not date_format:
        raise DataProcessingError("日期格式不能为空。")
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    result[column] = [p.strftime(date_format) if pd.notna(p) else o
                      for p, o in zip(parsed, original)]
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str, case: str = "upper") -> pd.DataFrame:
    """String processing: case conversion, space removal, or special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise DataProcessingError("字符串处理模式不正确。")
    if mode == "caseConversion":
        if case not in CASE_OPTIONS:
            raise DataProcessingError("大小写转换方式仅支持 upper、lower 或 title。")
        func = {"upper": str.upper, "lower": str.lower, "title": str.title}[case]
    elif mode == "spaceRemoval":
        func = lambda s: re.sub(r"\s+", "", s)
    else:
        func = lambda s: re.sub(r"[^\w\s]|_", "", s)
    result = df.copy()
    result[column] = [func(str(v)) if pd.notna(v) else v for v in result[column]]
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a formatting rule to all fields according to their inferred types."""
    types = get_field_types(df)
    result = df
    for col in list(df.columns):
        field_type = types[col]
        if field_type == FIELD_TYPE_NUMERICAL:
            result = format_numeric(result, col, rule.decimal_places, rule.number_format)
        elif field_type == FIELD_TYPE_DATE:
            result = standardize_dates(result, col, rule.date_format)
        elif field_type == FIELD_TYPE_CATEGORICAL and rule.string_mode:
            result = process_strings(result, col, rule.string_mode, rule.string_case)
    return result
