"""Data format operations (row/column transformation, formatting) and missing-value handling."""

import os
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.data_io import detect_data_type

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero", "drop")
MARKING_MARKS = {"none": "", "single": "'", "double": '"'}
STRING_MODES = ("none", "upper", "lower", "title", "strip_spaces", "filter_special")
MAPPING_HEADER_NAMES = {"原值", "旧值", "原始值", "key", "Key", "from"}
_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _require_numeric(df, column):
    _check_column(df, column)
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段 {column} 不是数值型字段。")


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method):
    """Fill (or drop) missing values of one column.

    method: 'mean' | 'median' | 'mode' | 'ffill' | 'bfill' | 'zero' | 'drop'
    Returns a new DataFrame.
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError("不支持的缺失值处理方法。")
    result = df.copy()
    series = result[column]
    if method == "drop":
        return result[series.notna()].reset_index(drop=True)
    if method == "mean":
        _require_numeric(df, column)
        result[column] = series.fillna(series.mean())
    elif method == "median":
        _require_numeric(df, column)
        result[column] = series.fillna(series.median())
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "zero":
        result[column] = series.fillna(0)
    return result


def drop_missing_rows(df):
    """Delete every record that contains at least one missing value."""
    return df.dropna().reset_index(drop=True)


def missing_value_statistics(df):
    """Return (field-level statistics, record-level statistics) DataFrames."""
    total_rows = len(df)
    field_missing = df.isna().sum()
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": field_missing.values.astype(int),
        "缺失比例": (field_missing.values / total_rows).round(4) if total_rows else 0.0,
    })
    record_missing = df.isna().sum(axis=1).values.astype(int)
    col_count = max(len(df.columns), 1)
    record_stats = pd.DataFrame({
        "记录行号": np.arange(1, total_rows + 1),
        "缺失字段数": record_missing,
        "缺失比例": np.round(record_missing / col_count, 4),
    })
    return field_stats, record_stats


# ---------------------------------------------------------------- transformation

def row_to_column(df, key_column, value_column, delimiter=",", prefix="", suffix=""):
    """Aggregate rows sharing the same key; values are wrapped with prefix/suffix and joined by delimiter."""
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = []
        for value in group[value_column]:
            text = "" if pd.isna(value) else str(value)
            items.append(prefix + text + suffix)
        rows.append({key_column: key, value_column: delimiter.join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df, columns, delimiter=",", connector=":", prefix="", suffix="", marking="none"):
    """Convert each record (row-by-row mode) into one text line.

    Each selected field becomes 'prefix + field + connector + marked value + suffix';
    fields of a record are joined by delimiter. marking: 'none' | 'single' | 'double'.
    """
    if marking not in MARKING_MARKS:
        raise ValueError("不支持的文本标记方式。")
    for col in columns:
        _check_column(df, col)
    mark = MARKING_MARKS[marking]
    results = []
    for _, row in df[columns].iterrows():
        items = []
        for col in columns:
            value = row[col]
            text = "" if pd.isna(value) else str(value)
            items.append(f"{prefix}{col}{connector}{mark}{text}{mark}{suffix}")
        results.append(delimiter.join(items))
    return pd.DataFrame({"转换结果": results})


# ---------------------------------------------------------------- formatting

def load_mapping_table(file_path):
    """Load a key-value mapping table (first column: original value, second: new value)."""
    if not file_path or not os.path.isfile(file_path):
        raise FileNotFoundError("映射表文件不存在，请检查路径。")
    ext = os.path.splitext(file_path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(file_path, header=None)
    elif ext == ".csv":
        table = pd.read_csv(file_path, header=None)
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    start = 0
    if not table.empty and str(table.iloc[0, 0]).strip() in MAPPING_HEADER_NAMES:
        start = 1
    for _, row in table.iloc[start:, :2].iterrows():
        if pd.isna(row.iloc[0]):
            continue
        mapping[str(row.iloc[0]).strip()] = row.iloc[1]
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def replace_enum_values(df, column, mapping):
    """Replace enumerated values using mapping; unmatched values are kept."""
    _check_column(df, column)
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_replace)
    return result


def format_numeric(df, columns, decimal_places=2, percentage=False, scientific=False):
    """Format numeric columns: rounding, percentage text or scientific notation text."""
    result = df.copy()
    for col in columns:
        _require_numeric(df, col)
        if scientific:
            result[col] = result[col].map(
                lambda v: np.nan if pd.isna(v) else f"{v:.{decimal_places}e}"
            )
        elif percentage:
            result[col] = result[col].map(
                lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
            )
        else:
            result[col] = result[col].round(decimal_places)
    return result


def standardize_dates(df, columns, date_format="%Y-%m-%d"):
    """Parse date-like columns and output them with date_format. Unparseable values are kept."""
    result = df.copy()
    for col in columns:
        _check_column(df, col)
        original = result[col]
        parsed = pd.to_datetime(original, errors="coerce")
        formatted = parsed.dt.strftime(date_format)
        result[col] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, columns, mode):
    """String processing: upper / lower / title / strip_spaces / filter_special."""
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理方式。")
    result = df.copy()
    if mode == "none":
        return result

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
        if mode == "strip_spaces":
            return re.sub(r"\s+", "", text)
        return _SPECIAL_CHARS.sub("", text)

    for col in columns:
        _check_column(df, col)
        result[col] = result[col].map(_process)
    return result


@dataclass
class FormatRule:
    """Formatting rule applied to data (also used when exporting)."""
    decimalPlaces: int = 2
    percentage: bool = False
    scientificNotation: bool = False
    dateFormat: str = "%Y-%m-%d"
    stringProcessingMode: str = "none"

    def apply(self, df, mapping=None):
        """Apply numeric, date, enum-mapping and string rules column by column."""
        result = df.copy()
        for col in list(result.columns):
            series = result[col]
            if pd.api.types.is_bool_dtype(series):
                continue
            if pd.api.types.is_numeric_dtype(series):
                result = format_numeric(
                    result, [col], self.decimalPlaces, self.percentage, self.scientificNotation
                )
            elif detect_data_type(series) == "日期型":
                result = standardize_dates(result, [col], self.dateFormat)
            else:
                if mapping:
                    result = replace_enum_values(result, col, mapping)
                if self.stringProcessingMode != "none":
                    result = process_strings(result, [col], self.stringProcessingMode)
        return result
