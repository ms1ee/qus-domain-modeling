"""Data format operations, missing-value handling, outlier handling, transformations and export formatting."""
from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from src import analysis

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
OUTLIER_MODES = ("mark", "nan", "clip", "median")
NUMBER_FORMATS = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
TEXT_MARKING_MODES = ("single", "double", "none")
TRANSFORM_MODES = ("row_to_column", "column_to_row")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("输入数据必须是 DataFrame。")
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _require_numeric(series: pd.Series, column: str) -> None:
    if analysis.infer_field_type(series) != analysis.FIELD_NUMERIC:
        raise ValueError(f"字段 '{column}' 不是数值型字段，无法执行该操作。")


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of `column`. method: mean, median, mode, zero, ffill, bfill."""
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式: {method}，可选: {', '.join(FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        _require_numeric(series, column)
        numeric = pd.to_numeric(series, errors="coerce")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = numeric.fillna(float(fill_value))
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def delete_missing_values(df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Delete records containing missing values in the given columns (all columns if None)."""
    subset = None
    if columns:
        for col in columns:
            _check_column(df, col)
        subset = list(columns)
    return df.dropna(subset=subset).reset_index(drop=True)


def missing_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """Missing statistics by field and by record."""
    total = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append(
            {
                "field": str(col),
                "missing_count": missing,
                "missing_ratio": missing / total if total else 0.0,
            }
        )
    field_stats = pd.DataFrame(
        field_rows, columns=["field", "missing_count", "missing_ratio"]
    )
    row_missing = df.isna().sum(axis=1)
    record_stats = {
        "total_records": total,
        "records_with_missing": int((row_missing > 0).sum()),
        "complete_records": int((row_missing == 0).sum()),
        "max_missing_per_record": int(row_missing.max()) if total else 0,
    }
    return {"field": field_stats, "record": record_stats}


# ---------------------------------------------------------------------------
# Outliers and normalization
# ---------------------------------------------------------------------------

def handle_outliers(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """Handle IQR outliers. mode: mark (add flag column), nan, clip, median."""
    _check_column(df, column)
    if mode not in OUTLIER_MODES:
        raise ValueError(f"不支持的异常值处理方式: {mode}")
    _require_numeric(df[column], column)
    lower, upper, _, _ = analysis.iqr_bounds(df[column])
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce")
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    if mode == "mark":
        result[f"{column}_异常标记"] = np.where(mask, "异常", "正常")
    elif mode == "nan":
        result[column] = values.mask(mask)
    elif mode == "clip":
        result[column] = values.clip(lower, upper)
    else:
        normal = values[~mask]
        if normal.empty:
            raise ValueError("去除异常值后没有剩余数据，无法计算中位数。")
        result[column] = values.mask(mask, float(normal.median()))
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Add a Z-score column '<column>_zscore' (population standard deviation)."""
    _check_column(df, column)
    _require_numeric(df[column], column)
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce")
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        z_values = values * 0.0
    else:
        z_values = (values - mean) / std
    result[f"{column}_zscore"] = z_values
    return result


# ---------------------------------------------------------------------------
# Format operations
# ---------------------------------------------------------------------------

def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values of `column` using a key-value mapping."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空，无法执行替换。")
    result = df.copy()
    result[column] = result[column].apply(
        lambda v: mapping.get(str(v), v) if pd.notna(v) else v
    )
    return result


def load_mapping_table(path: str) -> Dict[str, str]:
    """Load a mapping table (first column source value, second column target value)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    elif ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 .xlsx/.xls/.csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原始值、目标值。")
    table = table.iloc[:, :2].dropna(how="all")
    mapping: Dict[str, str] = {}
    for src, tgt in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(src):
            continue
        mapping[str(src).strip()] = "" if pd.isna(tgt) else str(tgt).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def format_numbers(
    df: pd.DataFrame, column: str, number_format: str = "fixed", decimal_places: int = 2
) -> pd.DataFrame:
    """Format numerical column: fixed decimals, percentage or scientific notation."""
    _check_column(df, column)
    _require_numeric(df[column], column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式: {number_format}")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须是 0-10 之间的整数。")
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce")
    if number_format == "fixed":
        result[column] = values.round(decimal_places)
    elif number_format == "percent":
        result[column] = values.apply(
            lambda v: f"{v * 100:.{decimal_places}f}%" if pd.notna(v) else v
        )
    else:
        result[column] = values.apply(
            lambda v: f"{v:.{decimal_places}e}" if pd.notna(v) else v
        )
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """Standardize date values into the given strftime format; unparseable values are kept."""
    _check_column(df, column)
    if not date_format:
        raise ValueError("日期格式不能为空。")
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def _transform_text(text: str, mode: str) -> str:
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
    raise ValueError(f"不支持的字符串处理方式: {mode}")


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    result = df.copy()
    result[column] = result[column].apply(
        lambda v: v if pd.isna(v) else _transform_text(str(v), mode)
    )
    return result


@dataclass
class FormattingRule:
    decimal_places: Optional[int] = None
    number_format: str = "fixed"
    date_format: Optional[str] = None
    string_processing_mode: Optional[str] = None
    mapping: Optional[Dict[str, str]] = None
    mapping_path: Optional[str] = None


def apply_formatting_rule(
    df: pd.DataFrame, rule: FormattingRule, columns: Optional[Sequence[str]] = None
) -> pd.DataFrame:
    """Apply a formatting rule to the given columns (all columns if None)."""
    result = df.copy()
    targets = list(columns) if columns else list(result.columns)
    for col in targets:
        _check_column(result, col)
        ftype = analysis.infer_field_type(result[col])
        if ftype == analysis.FIELD_NUMERIC:
            if rule.decimal_places is not None:
                result = format_numbers(result, col, rule.number_format, rule.decimal_places)
        elif ftype == analysis.FIELD_DATE:
            if rule.date_format:
                result = standardize_dates(result, col, rule.date_format)
        else:
            if rule.mapping:
                result = replace_enum_values(result, col, rule.mapping)
            if rule.string_processing_mode:
                result = process_strings(result, col, rule.string_processing_mode)
    return result


# ---------------------------------------------------------------------------
# Row-column transformation
# ---------------------------------------------------------------------------

@dataclass
class TransformationConfig:
    mode: str = "row_to_column"
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking: str = "none"

    def validate(self) -> None:
        if self.mode not in TRANSFORM_MODES:
            raise ValueError("转换模式无效。")
        if self.text_marking not in TEXT_MARKING_MODES:
            raise ValueError("文本标记方式无效。")
        if not self.delimiter:
            raise ValueError("分隔符不能为空。")


def _mark_text(text: str, marking: str) -> str:
    if marking == "single":
        return f"'{text}'"
    if marking == "double":
        return f'"{text}"'
    return text


def row_to_column(
    df: pd.DataFrame,
    key_columns: Sequence[str],
    value_column: str,
    config: TransformationConfig,
) -> pd.DataFrame:
    """Aggregate rows by key columns; values are joined by the delimiter.

    Key parts are joined with the connector; each value gets prefix/suffix.
    """
    config.validate()
    keys = list(key_columns)
    if not keys:
        raise ValueError("请至少指定一个聚合关键字段。")
    for col in keys + [value_column]:
        _check_column(df, col)
    if value_column in keys:
        raise ValueError("值字段不能与关键字段相同。")
    work = df.dropna(subset=[value_column])
    records: List[Dict[str, Any]] = []
    for key_values, group in work.groupby(keys, sort=False, dropna=False):
        if not isinstance(key_values, tuple):
            key_values = (key_values,)
        label = config.connector.join(
            "" if pd.isna(k) else str(k) for k in key_values
        )
        items = [f"{config.prefix}{v}{config.suffix}" for v in group[value_column]]
        records.append({"key": label, value_column: config.delimiter.join(items)})
    return pd.DataFrame(records, columns=["key", value_column])


def column_to_row(
    df: pd.DataFrame,
    column: str,
    config: TransformationConfig,
    key_columns: Optional[Sequence[str]] = None,
) -> pd.DataFrame:
    """Split each delimited cell into one row per item (row-by-row mode).

    Optional key columns are joined with the connector into a 'key' column.
    Each item gets prefix/suffix and the configured text marking.
    """
    config.validate()
    _check_column(df, column)
    keys = list(key_columns or [])
    for col in keys:
        _check_column(df, col)
    records: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        raw = row[column]
        if pd.isna(raw):
            continue
        label = None
        if keys:
            label = config.connector.join(
                "" if pd.isna(row[k]) else str(row[k]) for k in keys
            )
        for part in str(raw).split(config.delimiter):
            item = part.strip()
            if not item:
                continue
            value = _mark_text(f"{config.prefix}{item}{config.suffix}", config.text_marking)
            rec: Dict[str, Any] = {"value": value}
            if keys:
                rec = {"key": label, "value": value}
            records.append(rec)
    columns_out = (["key"] if keys else []) + ["value"]
    return pd.DataFrame(records, columns=columns_out)
