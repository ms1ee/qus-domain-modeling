"""Data format operations, missing value handling and formatting rules."""
import os
import re
import warnings
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional

import numpy as np
import pandas as pd
from pandas.api.types import is_numeric_dtype

from src.metadata import CATEGORICAL, DATE, NUMERIC, infer_data_type

TEXT_MARK_MODES = {
    "none": ("", ""),
    "double": ('"', '"'),
    "single": ("'", "'"),
    "bracket": ("[", "]"),
}
CANDIDATE_DELIMITERS = [",", ";", "\t", " "]
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMERIC_FORMATS = ("decimal", "percent", "scientific")
ISO_DATE_PATTERN = "%Y-%m-%d"


def check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _to_numeric_strict(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    invalid = series.notna() & numeric.isna()
    if invalid.any():
        raise ValueError("该字段包含非数值内容，无法使用该操作。")
    if numeric.notna().sum() == 0:
        raise ValueError("该字段没有有效数值，无法计算统计量。")
    return numeric


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill or drop missing values of `column` and return a new DataFrame.

    method: 'drop' | 'mean' | 'median' | 'mode' | 'ffill' | 'bfill' | 'constant:<value>'
    """
    check_column(df, column)
    if not isinstance(method, str) or not method.strip():
        raise ValueError("填充方式不能为空。")
    method = method.strip()
    result = df.copy()
    series = result[column]

    if method.lower().startswith("constant:"):
        value = method[len("constant:"):]
        if value == "":
            raise ValueError("常量填充的值不能为空。")
        if is_numeric_dtype(series):
            try:
                value = float(value)
            except ValueError as exc:
                raise ValueError("数值字段的填充常量必须是数字。") from exc
        result[column] = series.fillna(value)
        return result

    key = method.lower()
    if key == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)
    if key in ("mean", "median"):
        numeric = _to_numeric_strict(series)
        fill = numeric.mean() if key == "mean" else numeric.median()
        result[column] = numeric.fillna(fill)
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用于众数填充的有效值。")
        result[column] = series.fillna(modes.iloc[0])
    elif key == "ffill":
        result[column] = series.ffill()
    elif key == "bfill":
        result[column] = series.bfill()
    else:
        raise ValueError(f"不支持的填充方式：{method}")
    return result


def missing_statistics(df: pd.DataFrame) -> Dict:
    """Missing value statistics by field and by record."""
    total = len(df)
    field_missing = df.isna().sum().values
    field_df = pd.DataFrame({
        "字段名": list(df.columns),
        "缺失数量": [int(v) for v in field_missing],
        "缺失率": [round(v / total, 4) if total else 0.0 for v in field_missing],
    })
    row_missing = df.isna().any(axis=1) if df.shape[1] else pd.Series([], dtype=bool)
    missing_records = int(row_missing.sum())
    return {
        "field_stats": field_df,
        "total_records": total,
        "record_missing_count": missing_records,
        "record_missing_rate": (missing_records / total) if total else 0.0,
    }


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df: pd.DataFrame, key_column: str, value_column: str) -> pd.DataFrame:
    """Row-to-column conversion: rows sharing an aggregation key become one row with value_1..value_n."""
    check_column(df, key_column)
    check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    data = df[[key_column, value_column]].dropna(subset=[key_column]).copy()
    data["_seq"] = data.groupby(key_column).cumcount() + 1
    wide = data.pivot(index=key_column, columns="_seq", values=value_column)
    wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
    return wide.reset_index()


def detect_delimiter(series: pd.Series) -> str:
    """Automatically recognise the most frequent delimiter among comma/semicolon/Tab/space."""
    sample = [str(v) for v in series.dropna().head(200)]
    best, best_count = ",", 0
    for symbol in CANDIDATE_DELIMITERS:
        count = sum(text.count(symbol) for text in sample)
        if count > best_count:
            best, best_count = symbol, count
    return best


def _split_cell(value, delimiter: str):
    if pd.isna(value):
        return []
    text = str(value)
    parts = text.split() if delimiter == " " else text.split(delimiter)
    return [p.strip() for p in parts if p.strip()]


def column_to_row(df: pd.DataFrame, column: str, delimiter: Optional[str] = None,
                  prefix: str = "", suffix: str = "", mode: str = "explode",
                  connector: str = ", ", text_mark: str = "none") -> pd.DataFrame:
    """Column-to-row conversion.

    delimiter: symbol (',', ';', ' ', '\\t') or None for automatic detection.
    mode: 'explode' -> one output row per item; 'join' -> one string per record joined by connector.
    text_mark: 'none' | 'double' | 'single' | 'bracket'.
    """
    check_column(df, column)
    if mode not in ("explode", "join"):
        raise ValueError("转换模式必须为 explode 或 join。")
    if text_mark not in TEXT_MARK_MODES:
        raise ValueError("不支持的文本标记方式。")
    symbol = delimiter if delimiter else detect_delimiter(df[column])
    left, right = TEXT_MARK_MODES[text_mark]

    def build(value):
        return [f"{left}{prefix}{item}{suffix}{right}" for item in _split_cell(value, symbol)]

    items = df[column].apply(build)
    result = df.copy()
    if mode == "explode":
        result[column] = items
        result = result.explode(column)
        result = result[result[column].notna()].reset_index(drop=True)
    else:
        result[column] = items.apply(lambda lst: connector.join(lst))
    return result


# ---------------------------------------------------------------- formatting

def load_mapping_table(path: str) -> Dict[str, str]:
    """Load a key-value mapping table: first column = original value, second column = new value."""
    if not path or not os.path.isfile(path):
        raise ValueError("映射表文件不存在。")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, keep_default_na=False)
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str, keep_default_na=False)
    else:
        raise ValueError("映射表仅支持 .csv / .xlsx / .xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    table = table.iloc[:, :2]
    table = table[table.iloc[:, 0].astype(str).str.strip() != ""]
    if table.empty:
        raise ValueError("映射表没有有效记录。")
    mapping = dict(zip(table.iloc[:, 0].astype(str), table.iloc[:, 1].astype(str)))
    return mapping


def replace_enumerated(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key-value mapping; unmapped values are kept."""
    check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v), v))
    return result


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2,
                   numeric_format: str = "decimal") -> pd.DataFrame:
    """Numeric formatting: decimal places, percentage or scientific notation."""
    check_column(df, column)
    if not isinstance(decimals, int) or decimals < 0 or decimals > 15:
        raise ValueError("小数位数必须为 0 到 15 之间的整数。")
    if numeric_format not in NUMERIC_FORMATS:
        raise ValueError("不支持的数值格式。")
    numeric = pd.to_numeric(df[column], errors="coerce")
    if numeric.notna().sum() == 0 and df[column].notna().any():
        raise ValueError("该字段不是数值型，无法格式化。")
    result = df.copy()
    if numeric_format == "decimal":
        result[column] = numeric.round(decimals)
    elif numeric_format == "percent":
        result[column] = numeric.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = numeric.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df: pd.DataFrame, column: str, pattern: str = "ISO") -> pd.DataFrame:
    """Standardize dates to ISO 8601 (YYYY-MM-DD) or to a custom strftime pattern."""
    check_column(df, column)
    fmt = ISO_DATE_PATTERN if str(pattern).upper() == "ISO" else str(pattern)
    try:
        datetime(2000, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise ValueError("无效的日期格式字符串。") from exc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    result = df.copy()
    result[column] = parsed.dt.strftime(fmt)
    return result


def _apply_string_mode(text: str, mode: str) -> str:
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
    raise ValueError(f"不支持的字符串处理模式：{mode}")


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理模式。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else _apply_string_mode(str(v), mode))
    return result


@dataclass
class FormattingRule:
    decimal_places: Optional[int] = None
    numeric_format: Optional[str] = None
    date_pattern: Optional[str] = None
    string_mode: Optional[str] = None


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a formatting rule to every field according to its inferred data type."""
    result = df.copy()
    for column in list(result.columns):
        kind = infer_data_type(result[column])
        if kind == NUMERIC and (rule.numeric_format or rule.decimal_places is not None):
            decimals = rule.decimal_places if rule.decimal_places is not None else 2
            result = format_numeric(result, column, decimals, rule.numeric_format or "decimal")
        elif kind == DATE and rule.date_pattern:
            result = standardize_dates(result, column, rule.date_pattern)
        elif kind == CATEGORICAL and rule.string_mode:
            result = process_strings(result, column, rule.string_mode)
    return result
