"""Data format operations (row/column transformation, formatting rules) and content cleaning."""
import os
import re
import warnings
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from data_import import (
    DATA_TYPE_CATEGORICAL,
    DATA_TYPE_DATE,
    DATA_TYPE_NUMERICAL,
    coerce_numeric,
    infer_data_type,
)

MISSING_FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
TEXT_MARKING_MODES = {"single": "'", "double": '"', "none": ""}
TRANSFORM_MODES = ("row_to_column", "column_to_row")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("none", "upper", "lower", "title", "remove_spaces", "filter_special")
OUTLIER_HANDLING_MODES = ("mark", "clip", "remove")
ROW_TEXT_COLUMN = "行文本"
COMBINED_COLUMN = "合并结果"
ZSCORE_SUFFIX = "_zscore"
OUTLIER_MARK_SUFFIX = "_是否异常"


@dataclass
class TransformationConfig:
    """Configuration of row/column transformation.

    delimiter: separator placed between items.
    connector: text glued between a key and its aggregated values (row-to-column),
               and used to join row texts when they are combined (column-to-row).
    prefix/suffix: text wrapped around every item.
    text_marking_mode: 'single', 'double' or 'none' (only used in column-to-row).
    """
    mode: str = "row_to_column"
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "%Y-%m-%d"
    string_processing_mode: str = "none"
    mapping_path: Optional[str] = None


# ---------------------------------------------------------------- helpers

def is_missing(value: Any) -> bool:
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def to_text(value: Any) -> str:
    if is_missing(value):
        return ""
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def require_columns(df: pd.DataFrame, columns: Any) -> None:
    if isinstance(columns, str):
        columns = [columns]
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise KeyError(f"字段不存在：{'、'.join(map(str, missing))}")


def numeric_values(df: pd.DataFrame, column: str) -> pd.Series:
    require_columns(df, column)
    values = coerce_numeric(df[column])
    if values is None:
        raise ValueError(f"字段“{column}”不是数值字段，无法执行该操作。")
    return values.astype(float)


def _mark_text(text: str, mode: str) -> str:
    quote = TEXT_MARKING_MODES[mode]
    return f"{quote}{text}{quote}"


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of a column. method: mean/median/mode/ffill/bfill/zero."""
    require_columns(df, column)
    if method not in MISSING_FILL_METHODS:
        raise ValueError(f"不支持的填充方式“{method}”，可选：{'、'.join(MISSING_FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    if method == "zero":
        values = numeric_values(result, column)
        result[column] = values.fillna(0.0)
    elif method in ("mean", "median"):
        values = numeric_values(result, column)
        fill_value = values.mean() if method == "mean" else values.median()
        if is_missing(fill_value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = values.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def fill_missing_with_constant(df: pd.DataFrame, column: str, value: str) -> pd.DataFrame:
    require_columns(df, column)
    fill_value: Any = value
    if pd.api.types.is_numeric_dtype(df[column]):
        try:
            fill_value = float(value)
        except ValueError as exc:
            raise ValueError("数值字段的填充常量必须是数字。") from exc
    result = df.copy()
    result[column] = df[column].fillna(fill_value)
    return result


def delete_missing_rows(df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Delete records that contain missing values in the given columns (all columns if None)."""
    if columns:
        require_columns(df, list(columns))
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def missing_value_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """Statistics by field dimension and record dimension."""
    missing_matrix = df.isna()
    field_ratio = {str(column): float(ratio) for column, ratio in missing_matrix.mean().items()}
    record_missing = missing_matrix.sum(axis=1).astype(int)
    return {
        "field_missing_ratio": field_ratio,
        "record_missing_count": record_missing,
        "total_missing_cells": int(missing_matrix.sum().sum()),
        "complete_record_count": int((record_missing == 0).sum()),
        "record_count": int(len(df)),
    }


# ---------------------------------------------------------------- outliers and z-score

def handle_outliers(df: pd.DataFrame, column: str, mode: str,
                    lower: float, upper: float) -> pd.DataFrame:
    """Handle outliers outside [lower, upper]. mode: mark / clip / remove."""
    if mode not in OUTLIER_HANDLING_MODES:
        raise ValueError(f"不支持的异常值处理方式“{mode}”。")
    values = numeric_values(df, column)
    mask = (values < lower) | (values > upper)
    result = df.copy()
    if mode == "mark":
        result[column + OUTLIER_MARK_SUFFIX] = mask.to_numpy(dtype=bool)
    elif mode == "clip":
        result[column] = values.clip(lower=lower, upper=upper)
    else:
        result = result[~mask.to_numpy(dtype=bool)].reset_index(drop=True)
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> Tuple[pd.DataFrame, float, float]:
    """Add a Z-score normalized column. Returns (result, mean, standard deviation)."""
    values = numeric_values(df, column)
    mean = float(values.mean())
    std = float(values.std(ddof=1))
    if np.isnan(mean) or np.isnan(std) or std == 0:
        raise ValueError("字段标准差为0或有效样本不足，无法进行Z-score标准化。")
    result = df.copy()
    result[column + ZSCORE_SUFFIX] = ((values - mean) / std).to_numpy()
    return result, mean, std


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  config: TransformationConfig) -> pd.DataFrame:
    """Aggregate value_column by key_column: one output row per key."""
    require_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    groups: Dict[Any, List[str]] = {}
    for key, value in zip(df[key_column], df[value_column]):
        if is_missing(key):
            continue
        bucket = groups.setdefault(key, [])
        if is_missing(value):
            continue
        bucket.append(f"{config.prefix}{to_text(value)}{config.suffix}")
    rows = []
    for key, items in groups.items():
        joined = config.delimiter.join(items)
        rows.append({
            key_column: key,
            value_column: joined,
            COMBINED_COLUMN: f"{to_text(key)}{config.connector}{joined}",
        })
    return pd.DataFrame(rows, columns=[key_column, value_column, COMBINED_COLUMN])


def column_to_row(df: pd.DataFrame, columns: Sequence[str],
                  config: TransformationConfig) -> pd.DataFrame:
    """Row-by-row mode: each record becomes one text line built from the selected columns."""
    if not columns:
        raise ValueError("请至少选择一个字段。")
    if config.text_marking_mode not in TEXT_MARKING_MODES:
        raise ValueError("文本标记方式不合法。")
    require_columns(df, list(columns))
    texts = []
    for record in df[list(columns)].itertuples(index=False, name=None):
        items = [_mark_text(to_text(value), config.text_marking_mode) for value in record]
        texts.append(f"{config.prefix}{config.delimiter.join(items)}{config.suffix}")
    return pd.DataFrame({ROW_TEXT_COLUMN: texts})


def combine_row_texts(result: pd.DataFrame, connector: str) -> str:
    """Join row texts produced by column_to_row with the connector."""
    return connector.join(str(text) for text in result[ROW_TEXT_COLUMN].tolist())


# ---------------------------------------------------------------- enumeration replacement

def load_mapping_table(file_path: str) -> Dict[str, str]:
    """Load a key-value mapping table: first column original value, second column new value."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"映射表文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(file_path, dtype=str)
    elif ext in (".xlsx", ".xls"):
        try:
            table = pd.read_excel(file_path, dtype=str)
        except ImportError as exc:
            raise ValueError("读取 .xls 映射表需要 xlrd 库，请使用 .xlsx 或 .csv 格式。") from exc
    else:
        raise ValueError("映射表仅支持 .xlsx 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping: Dict[str, str] = {}
    for old_value, new_value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if is_missing(old_value):
            continue
        mapping[str(old_value).strip()] = "" if is_missing(new_value) else str(new_value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    require_columns(df, column)

    def _replace(value: Any) -> Any:
        if is_missing(value):
            return value
        return mapping.get(to_text(value).strip(), value)

    result = df.copy()
    result[column] = result[column].map(_replace)
    return result


# ---------------------------------------------------------------- formatting

def format_numeric(df: pd.DataFrame, column: str, decimal_places: int = 2,
                   number_format: str = "decimal") -> pd.DataFrame:
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式“{number_format}”。")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须是 0 至 10 之间的整数。")
    values = numeric_values(df, column)
    result = df.copy()
    if number_format == "decimal":
        result[column] = values.round(decimal_places)
    elif number_format == "percent":
        result[column] = values.map(
            lambda v: np.nan if is_missing(v) else f"{v * 100:.{decimal_places}f}%")
    else:
        result[column] = values.map(
            lambda v: np.nan if is_missing(v) else f"{v:.{decimal_places}e}")
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    require_columns(df, column)
    try:
        datetime.now().strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"日期格式“{date_format}”不合法。") from exc
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式“{mode}”。")
    result = df.copy()
    if mode == "none":
        return result

    def _transform(value: Any) -> Any:
        if is_missing(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)

    result[column] = result[column].map(_transform)
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a formatting rule to every field according to its inferred type."""
    result = df.copy()
    mapping = load_mapping_table(rule.mapping_path) if rule.mapping_path else None
    for column in list(result.columns):
        data_type = infer_data_type(result[column])
        if mapping and data_type == DATA_TYPE_CATEGORICAL:
            result = replace_enum_values(result, column, mapping)
        if data_type == DATA_TYPE_NUMERICAL:
            result = format_numeric(result, column, rule.decimal_places, rule.number_format)
        elif data_type == DATA_TYPE_DATE:
            result = standardize_dates(result, column, rule.date_format)
        elif rule.string_processing_mode != "none":
            result = process_strings(result, column, rule.string_processing_mode)
    return result
