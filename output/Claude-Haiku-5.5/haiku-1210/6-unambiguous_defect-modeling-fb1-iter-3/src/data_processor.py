"""Data format operations, formatting rules and data content cleaning functions."""

from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from src import analysis

DATA_TYPE_NUMERICAL = "numerical"
DATA_TYPE_CATEGORICAL = "categorical"
DATA_TYPE_DATE = "date"

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
DELIMITERS = (",", ";", " ", "\t")
TEXT_MARKING_MODES = ("none", "double", "single", "minimal", "bracket")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("none", "upper", "lower", "title", "trim", "remove_spaces", "filter_special")
ISO_DATE_FORMAT = "%Y-%m-%d"
MAX_DECIMAL_PLACES = 10


@dataclass
class FormattingRule:
    """Formatting rules applied during data export."""
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "iso"          # "iso" or a custom strftime pattern
    string_mode: str = "none"


# ---------------------------------------------------------------------------
# Helpers and metadata
# ---------------------------------------------------------------------------

def is_blank_value(value: Any) -> bool:
    """True for None, NaN/NaT and whitespace-only strings."""
    if isinstance(value, str):
        return value.strip() == ""
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def infer_data_type(series: pd.Series) -> str:
    """Classify a field as numerical, date or categorical."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATA_TYPE_DATE
    if analysis.is_numeric_column(series):
        return DATA_TYPE_NUMERICAL
    non_null = series.dropna()
    if non_null.empty:
        return DATA_TYPE_CATEGORICAL
    sample = non_null.head(200).astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if bool(parsed.notna().all()):
        return DATA_TYPE_DATE
    return DATA_TYPE_CATEGORICAL


def get_field_metadata(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Field name, inferred data type and missing value proportion for every field."""
    total = len(df)
    result = []
    for col in df.columns:
        series = df[col]
        missing = int(sum(is_blank_value(v) for v in series)) if total else 0
        result.append({
            "name": str(col),
            "data_type": infer_data_type(series),
            "missing_proportion": (missing / total) if total else 0.0,
        })
    return result


def missing_mask(df: pd.DataFrame) -> pd.DataFrame:
    """Boolean DataFrame marking missing cells (NaN, None, blank strings)."""
    if df.empty:
        return pd.DataFrame(False, index=df.index, columns=df.columns)
    return df.apply(lambda col: col.map(is_blank_value)).astype(bool)


def missing_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """Missing value statistics by field and by record."""
    mask = missing_mask(df)
    total = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(mask[col].sum())
        field_rows.append({
            "field": str(col),
            "missing_count": missing,
            "missing_proportion": (missing / total) if total else 0.0,
        })
    fields = pd.DataFrame(field_rows, columns=["field", "missing_count", "missing_proportion"])
    record_missing_counts = mask.sum(axis=1).astype(int)
    records_with_missing = int((record_missing_counts > 0).sum())
    return {
        "fields": fields,
        "total_records": total,
        "records_with_missing": records_with_missing,
        "record_missing_ratio": (records_with_missing / total) if total else 0.0,
        "record_missing_counts": record_missing_counts,
    }


# ---------------------------------------------------------------------------
# Missing value handling
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of a field.

    method: "mean", "median" (numerical fields), "mode", "zero",
            "ffill" (forward fill), "bfill" (backward fill).
    Returns the filled DataFrame (a copy).
    """
    analysis.require_column(df, column)
    method_key = str(method).strip().lower()
    if method_key not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法: {method}")

    result = df.copy()
    series = result[column].map(lambda v: np.nan if is_blank_value(v) else v)

    if method_key in ("mean", "median"):
        if not analysis.is_numeric_column(series):
            raise ValueError("均值/中位数填充仅适用于数值字段")
        numeric = analysis.to_numeric(series)
        valid = numeric.dropna()
        if valid.empty:
            raise ValueError("该字段没有可用于计算的数值")
        fill_value = float(valid.mean()) if method_key == "mean" else float(valid.median())
        result[column] = numeric.fillna(fill_value)
    elif method_key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有可用于计算众数的数据")
        result[column] = series.fillna(modes.iloc[0])
    elif method_key == "zero":
        result[column] = series.fillna(0)
    elif method_key == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def remove_missing_records(df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Delete records that contain missing values in the given fields (default: all fields)."""
    columns = list(columns) if columns else list(df.columns)
    for col in columns:
        analysis.require_column(df, col)
    mask = missing_mask(df)
    keep = ~mask[columns].any(axis=1).to_numpy()
    return df.loc[keep].copy()


def remove_missing_fields(df: pd.DataFrame, threshold: float = 0.5) -> pd.DataFrame:
    """Delete fields whose missing proportion is greater than the threshold (0-1)."""
    if not 0 <= threshold <= 1:
        raise ValueError("缺失比例阈值必须在 0 到 1 之间")
    ratio = missing_mask(df).mean()
    to_drop = [col for col in df.columns if ratio[col] > threshold]
    return df.drop(columns=to_drop).copy()


# ---------------------------------------------------------------------------
# Outliers and Z-score
# ---------------------------------------------------------------------------

def zscore_normalize(df: pd.DataFrame, column: str, new_column: Optional[str] = None) -> pd.DataFrame:
    """Add a Z-score normalised column of a numerical field."""
    analysis.require_column(df, column)
    if not analysis.is_numeric_column(df[column]):
        raise ValueError("Z-score 转换仅适用于数值字段")
    result = df.copy()
    name = new_column or f"{column}_zscore"
    result[name] = analysis.zscore_series(result[column])
    return result


def handle_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                    threshold: Optional[float] = None,
                    handling_mode: str = "mark") -> Tuple[pd.DataFrame, int]:
    """Detect outliers and handle them.

    method: "iqr" or "zscore" (threshold default 3.0 for z-score).
    handling_mode: "mark" (add flag column), "replace" (replace with median), "remove".
    Returns (result DataFrame, number of outliers detected).
    """
    analysis.require_column(df, column)
    if not analysis.is_numeric_column(df[column]):
        raise ValueError("异常值处理仅适用于数值字段")
    values = analysis.to_numeric(df[column])
    method_key = str(method).strip().lower()

    if method_key == "iqr":
        lower, upper = analysis.iqr_bounds(values)
        is_outlier = (values < lower) | (values > upper)
    elif method_key == "zscore":
        limit = analysis.DEFAULT_ZSCORE_THRESHOLD if threshold is None else float(threshold)
        if limit <= 0:
            raise ValueError("Z-score 阈值必须大于 0")
        is_outlier = analysis.zscore_series(values).abs() > limit
    else:
        raise ValueError(f"不支持的异常值检测方法: {method}")
    is_outlier = is_outlier.fillna(False).astype(bool)

    result = df.copy()
    mode_key = str(handling_mode).strip().lower()
    if mode_key == "mark":
        result[f"{column}_is_outlier"] = is_outlier.to_numpy()
    elif mode_key == "replace":
        normal_values = values[~is_outlier.to_numpy()]
        median = float(normal_values.median()) if not normal_values.dropna().empty else float("nan")
        result[column] = values.where(~is_outlier.to_numpy(), median)
    elif mode_key == "remove":
        result = result.loc[~is_outlier.to_numpy()].copy()
    else:
        raise ValueError(f"不支持的异常值处理方式: {handling_mode}")
    return result, int(is_outlier.sum())


# ---------------------------------------------------------------------------
# Row-column transformation
# ---------------------------------------------------------------------------

def _text_of(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def detect_delimiter_in_series(series: pd.Series) -> str:
    """Automatically recognise the most frequent delimiter (comma/semicolon/space/Tab)."""
    counts = {d: 0 for d in DELIMITERS}
    for value in series:
        if isinstance(value, str):
            for d in DELIMITERS:
                counts[d] += value.count(d)
    best = max(DELIMITERS, key=lambda d: counts[d])
    return best if counts[best] > 0 else ","


def _split_cell(text: str, delimiter: str) -> List[str]:
    if delimiter == " ":
        parts = text.split()
    else:
        parts = [p.strip() for p in text.split(delimiter)]
    return [p for p in parts if p != ""]


def apply_text_marking(text: str, mode: str) -> str:
    """Wrap text according to the text marking mode."""
    mode_key = str(mode).strip().lower()
    if mode_key not in TEXT_MARKING_MODES:
        raise ValueError(f"不支持的文本标记方式: {mode}")
    if mode_key == "none":
        return text
    if mode_key == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode_key == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode_key == "bracket":
        return "[" + text + "]"
    needs_quote = any(ch in text for ch in ',;\t\n"') or text != text.strip()
    if needs_quote:
        return '"' + text.replace('"', '""') + '"'
    return text


def row_to_column(df: pd.DataFrame, key_column: str, value_columns: Sequence[str],
                  connector: str = ", ", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-to-column conversion: group by the aggregation key and join the values of
    each selected value column with the connector; prefix/suffix are added to each item."""
    analysis.require_column(df, key_column)
    value_columns = list(value_columns)
    if not value_columns:
        raise ValueError("请至少选择一个需要汇总的字段")
    for col in value_columns:
        analysis.require_column(df, col)
        if col == key_column:
            raise ValueError("汇总字段不能与聚合关键字段相同")

    rows = []
    grouped = df.groupby(key_column, sort=False, dropna=False)
    for key, group in grouped:
        row: Dict[str, Any] = {key_column: key}
        for col in value_columns:
            items = [f"{prefix}{_text_of(v)}{suffix}" for v in group[col] if not is_blank_value(v)]
            row[col] = connector.join(items)
        rows.append(row)
    return pd.DataFrame(rows, columns=[key_column] + value_columns)


def column_to_row(df: pd.DataFrame, column: str, delimiter: Optional[str] = None,
                  prefix: str = "", suffix: str = "", text_marking: str = "none") -> pd.DataFrame:
    """Column-to-row conversion: each item of a delimited cell becomes its own row.

    delimiter None means automatic recognition (comma/semicolon/space/Tab).
    """
    analysis.require_column(df, column)
    delim = delimiter if delimiter else detect_delimiter_in_series(df[column])
    records: List[Dict[str, Any]] = []
    for record in df.to_dict("records"):
        value = record[column]
        if is_blank_value(value):
            records.append(dict(record))
            continue
        if isinstance(value, str):
            items = _split_cell(value, delim)
        else:
            items = [_text_of(value)]
        if not items:
            records.append(dict(record))
            continue
        for item in items:
            new_record = dict(record)
            new_record[column] = apply_text_marking(f"{prefix}{item}{suffix}", text_marking)
            records.append(new_record)
    return pd.DataFrame(records, columns=list(df.columns))


# ---------------------------------------------------------------------------
# Data formatting
# ---------------------------------------------------------------------------

def load_mapping_table(path: str) -> Dict[str, str]:
    """Load an enumerated value mapping table (first column: original value, second: new value)."""
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, dtype=str)
        else:
            raise ValueError("映射表仅支持 .csv 或 .xlsx 格式")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"无法读取映射表: {exc}")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值, 新值）")
    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if is_blank_value(old):
            continue
        mapping[str(old).strip()] = "" if is_blank_value(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系")
    return mapping


def map_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key-value mapping table."""
    analysis.require_column(df, column)
    result = df.copy()

    def replace(value: Any) -> Any:
        if is_blank_value(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(replace)
    return result


def format_numeric(df: pd.DataFrame, column: str, decimal_places: int = 2,
                   number_format: str = "decimal") -> pd.DataFrame:
    """Format numerical values as decimal, percentage or scientific notation text."""
    analysis.require_column(df, column)
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= MAX_DECIMAL_PLACES:
        raise ValueError(f"小数位数必须是 0 到 {MAX_DECIMAL_PLACES} 之间的整数")
    fmt_key = str(number_format).strip().lower()
    if fmt_key not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数字格式: {number_format}")

    original = df[column]
    numeric = analysis.to_numeric(original)
    new_values = []
    for orig, val in zip(original, numeric):
        if pd.isna(val):
            new_values.append(orig)
        elif fmt_key == "decimal":
            new_values.append(f"{val:.{decimal_places}f}")
        elif fmt_key == "percent":
            new_values.append(f"{val * 100:.{decimal_places}f}%")
        else:
            new_values.append(f"{val:.{decimal_places}e}")
    result = df.copy()
    result[column] = pd.Series(new_values, index=df.index, dtype=object)
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "iso") -> pd.DataFrame:
    """Standardise date values. date_format "iso" -> YYYY-MM-DD (ISO 8601), otherwise a strftime pattern."""
    analysis.require_column(df, column)
    if str(date_format).strip().lower() == "iso":
        fmt = ISO_DATE_FORMAT
    else:
        fmt = str(date_format)
        if "%" not in fmt:
            raise ValueError("自定义日期格式需包含 % 占位符，例如 %Y/%m/%d")
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    new_values = []
    for p, orig in zip(parsed, original):
        if pd.isna(p):
            new_values.append(orig)
        else:
            new_values.append(p.strftime(fmt))
    result = df.copy()
    result[column] = pd.Series(new_values, index=df.index, dtype=object)
    return result


def _transform_text(value: Any, mode: str) -> Any:
    if is_blank_value(value):
        return value
    text = str(value)
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return re.sub(r"\s+", " ", text).strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^\w\s]", "", text).strip()
    return text


def string_process(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    analysis.require_column(df, column)
    mode_key = str(mode).strip().lower()
    if mode_key not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    result = df.copy()
    if mode_key == "none":
        return result
    result[column] = result[column].map(lambda v: _transform_text(v, mode_key))
    return result


def apply_formatting_rules(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a formatting rule to all fields according to their inferred data types."""
    result = df.copy()
    types = {col: infer_data_type(df[col]) for col in df.columns}
    for col, data_type in types.items():
        if data_type == DATA_TYPE_NUMERICAL:
            result = format_numeric(result, col, rule.decimal_places, rule.number_format)
        elif data_type == DATA_TYPE_DATE:
            result = standardize_dates(result, col, rule.date_format)
        elif rule.string_mode != "none":
            result = string_process(result, col, rule.string_mode)
    return result
