"""Data format operations (row/column transformation, formatting rules),
enumerated value mapping and missing-value handling."""

import os
import re
import warnings
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional

import pandas as pd

from analysis import require_numeric, try_numeric

NUMBER_FORMATS = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
TEXT_MARKS = {"single": "'", "double": '"', "none": ""}
DELIMITER_PATTERNS = {
    "comma": r"[,，]",
    "semicolon": r"[;；]",
    "space": r"\s+",
    "tab": r"\t",
}
ISO_DATE_FORMAT = "%Y-%m-%d"


@dataclass
class FormattingRule:
    decimalPlaces: Optional[int] = None
    numberFormat: Optional[str] = None
    dateFormat: Optional[str] = None
    stringProcessingMode: Optional[str] = None


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


# ---------------------------------------------------------------- missing values

def missing_by_field(df: pd.DataFrame) -> pd.DataFrame:
    """Missing count and rate per field."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rate = round(missing / total, 4) if total else 0.0
        rows.append({"字段名": col, "缺失数量": missing, "缺失率": rate})
    return pd.DataFrame(rows, columns=["字段名", "缺失数量", "缺失率"])


def missing_by_record(df: pd.DataFrame) -> pd.DataFrame:
    """Missing field count and rate per record (1-based row number)."""
    counts = df.isna().sum(axis=1).to_numpy()
    total_cols = max(df.shape[1], 1)
    return pd.DataFrame({
        "记录行号": list(range(1, len(df) + 1)),
        "缺失字段数": counts,
        "缺失率": [round(int(c) / total_cols, 4) for c in counts],
    }, columns=["记录行号", "缺失字段数", "缺失率"])


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Handle missing values of one column.

    method: 'drop' (delete records with missing value), 'mean', 'median',
    'mode', or 'custom:<value>' to fill with a custom value.
    Returns a new DataFrame.
    """
    _check_column(df, column)
    method = str(method).strip()
    result = df.copy()
    series = result[column]

    if method == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)

    numeric_series = try_numeric(series)
    if method.startswith("custom:"):
        raw_value = method[len("custom:"):]
        if raw_value == "":
            raise ValueError("自定义填充值不能为空。")
        if numeric_series is not None:
            try:
                fill_value = float(raw_value)
            except ValueError as exc:
                raise ValueError("数值字段的自定义填充值必须为数字。") from exc
            result[column] = numeric_series
        else:
            fill_value = raw_value
    elif method in ("mean", "median"):
        if numeric_series is None:
            raise ValueError("均值/中位数填充仅适用于数值字段。")
        result[column] = numeric_series
        fill_value = numeric_series.mean() if method == "mean" else numeric_series.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有有效数值，无法计算统计量。")
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        fill_value = modes.iloc[0]
    else:
        raise ValueError(f"不支持的填充方式：{method}")

    result[column] = result[column].fillna(fill_value)
    return result


# ---------------------------------------------------------------- mapping

def _read_csv_flexible(path: str) -> pd.DataFrame:
    last_error = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"无法解析映射文件编码：{last_error}")


def read_mapping_file(path: str) -> Dict[str, str]:
    """Read a two-column mapping table (original value, replacement value)."""
    if not os.path.isfile(path):
        raise ValueError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = _read_csv_flexible(path)
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 csv、xlsx、xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原始值, 替换值）。")
    mapping: Dict[str, str] = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射条目。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using the mapping table."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v).strip(), v)
    )
    return result


# ---------------------------------------------------------------- number / date / string

def format_numbers(df: pd.DataFrame, column: str, decimals: int, number_format: str = "fixed") -> pd.DataFrame:
    """Numeric formatting: fixed decimals, percentage or scientific notation."""
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式类型无效。")
    numeric = require_numeric(df, column)
    result = df.copy()
    if number_format == "fixed":
        result[column] = numeric.round(decimals)
    elif number_format == "percent":
        result[column] = numeric.map(
            lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else x
        )
    else:
        result[column] = numeric.map(
            lambda x: f"{x:.{decimals}e}" if pd.notna(x) else x
        )
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "ISO") -> pd.DataFrame:
    """Standardize date values to ISO 8601 (YYYY-MM-DD) or a custom strftime format.
    Values that cannot be parsed are kept unchanged."""
    _check_column(df, column)
    fmt = ISO_DATE_FORMAT if str(date_format).strip().upper() == "ISO" else str(date_format).strip()
    if not fmt:
        raise ValueError("日期格式不能为空。")
    try:
        datetime(2000, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{fmt}") from exc
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    result = df.copy()
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), series)
    return result


def _apply_string_mode(value, mode: str):
    if pd.isna(value):
        return value
    text = str(value)
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip":
        return text.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^\w\s]", "", text)
    raise ValueError("字符串处理模式无效。")


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    result = df.copy()
    result[column] = result[column].map(lambda v: _apply_string_mode(v, mode))
    return result


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  prefix: str = "", suffix: str = "", connector: str = "_") -> pd.DataFrame:
    """Row-to-column conversion: values sharing the same key become several columns.
    New column names: prefix + value column + connector + sequence number + suffix."""
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同。")
    work = df[[key_column, value_column]].dropna(subset=[key_column]).copy()
    if work.empty:
        raise ValueError("没有有效的聚合键数据。")
    work["_序号"] = work.groupby(key_column).cumcount() + 1
    wide = work.pivot(index=key_column, columns="_序号", values=value_column)
    wide.columns = [f"{prefix}{value_column}{connector}{int(c)}{suffix}" for c in wide.columns]
    return wide.reset_index()


def detect_delimiter_pattern(series: pd.Series) -> Optional[str]:
    """Automatically recognize the most frequent common delimiter in a column."""
    sample = series.dropna().astype(str).head(500)
    best_pattern = None
    best_count = 0
    for pattern in DELIMITER_PATTERNS.values():
        count = sum(len(re.findall(pattern, text)) for text in sample)
        if count > best_count:
            best_count = count
            best_pattern = pattern
    return best_pattern


def _tokenize(value, pattern: Optional[str]):
    if pd.isna(value):
        return []
    text = str(value)
    parts = [text] if pattern is None else re.split(pattern, text)
    return [part.strip() for part in parts if part and part.strip()]


def split_column_to_rows(df: pd.DataFrame, column: str, delimiter: str = "auto",
                         text_mark: str = "none", prefix: str = "", suffix: str = "",
                         connector: str = "") -> pd.DataFrame:
    """Column-to-row conversion (row-by-row mode).

    delimiter: 'auto', 'comma', 'semicolon', 'space' or 'tab'.
    text_mark: 'single', 'double' or 'none' (quote marking of each token).
    prefix/suffix are added to each token. If connector is given, an extra column
    '<column>_合并' holds all formatted tokens of the source row joined by connector.
    """
    _check_column(df, column)
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记模式无效。")
    if delimiter == "auto":
        pattern = detect_delimiter_pattern(df[column])
    elif delimiter in DELIMITER_PATTERNS:
        pattern = DELIMITER_PATTERNS[delimiter]
    else:
        raise ValueError("分隔符类型无效。")
    mark = TEXT_MARKS[text_mark]

    positions, values, combined = [], [], []
    for pos, raw in enumerate(df[column].tolist()):
        tokens = _tokenize(raw, pattern)
        items = [f"{mark}{prefix}{tok}{suffix}{mark}" for tok in tokens] or [None]
        joined = connector.join(items) if tokens else None
        for item in items:
            positions.append(pos)
            values.append(item)
            combined.append(joined)

    result = df.iloc[positions].reset_index(drop=True)
    result[column] = values
    if connector:
        result[f"{column}_合并"] = combined
    return result


# ---------------------------------------------------------------- export formatting

def apply_formatting_rules(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a configured formatting rule to a copy of the DataFrame."""
    result = df.copy()
    for col in list(result.columns):
        series = result[col]
        if rule.decimalPlaces is not None and pd.api.types.is_float_dtype(series):
            if rule.numberFormat in ("percent", "scientific"):
                result = format_numbers(result, col, rule.decimalPlaces, rule.numberFormat)
            else:
                result[col] = series.round(rule.decimalPlaces)
        elif rule.dateFormat and pd.api.types.is_datetime64_any_dtype(series):
            result[col] = series.dt.strftime(rule.dateFormat)
        elif rule.stringProcessingMode in STRING_MODES and pd.api.types.is_object_dtype(series):
            result[col] = series.map(lambda v, m=rule.stringProcessingMode: _apply_string_mode(v, m))
    return result
