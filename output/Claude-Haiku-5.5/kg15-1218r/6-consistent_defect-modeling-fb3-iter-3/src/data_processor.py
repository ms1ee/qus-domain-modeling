"""Data format operations (row/column transformation, formatting) and content cleaning."""

import re
import warnings
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

import analysis

ROW_TO_COLUMN = "row_to_column"
COLUMN_TO_ROW = "column_to_row"
TRANSFORM_MODES = (ROW_TO_COLUMN, COLUMN_TO_ROW)
COLUMN_TO_ROW_DELIMITER = ","
TEXT_MARKING_MODES = {"single": "'", "double": '"', "none": ""}
NUMERIC_FORMAT_TYPES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
DATE_TARGET_FORMATS = ("iso8601",)
MISSING_FILL_METHODS = ("mean", "median", "mode")
OUTLIER_HANDLINGS = ("mark", "replace_missing", "replace_median", "clip")
CONVERTED_COLUMN = "converted"


@dataclass
class TransformationConfig:
    mode: str = ROW_TO_COLUMN
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    textMarkingMode: str = "none"

    def validate(self) -> None:
        if self.mode not in TRANSFORM_MODES:
            raise ValueError(f"不支持的转换模式: {self.mode}")
        if self.textMarkingMode not in TEXT_MARKING_MODES:
            raise ValueError(f"不支持的文本标记模式: {self.textMarkingMode}")
        if self.mode == ROW_TO_COLUMN and self.delimiter == "":
            raise ValueError("分隔符不能为空。")


@dataclass
class FormatRules:
    value_mappings: Dict[str, Dict[str, str]] = field(default_factory=dict)
    numeric_rules: Dict[str, Tuple[int, str]] = field(default_factory=dict)
    date_rules: Dict[str, str] = field(default_factory=dict)
    string_rules: Dict[str, str] = field(default_factory=dict)

    def is_empty(self) -> bool:
        return not (self.value_mappings or self.numeric_rules or self.date_rules or self.string_rules)

    def describe(self) -> List[str]:
        lines: List[str] = []
        for col, mapping in self.value_mappings.items():
            pairs = "; ".join(f"{k}={v}" for k, v in mapping.items())
            lines.append(f"枚举替换 [{col}]: {pairs}")
        for col, (places, fmt) in self.numeric_rules.items():
            lines.append(f"数值格式 [{col}]: 小数位={places}, 类型={fmt}")
        for col, target in self.date_rules.items():
            lines.append(f"日期标准化 [{col}]: {target}")
        for col, mode in self.string_rules.items():
            lines.append(f"字符串处理 [{col}]: {mode}")
        return lines


def _is_missing(value) -> bool:
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _check_columns(df: pd.DataFrame, columns) -> None:
    for col in columns:
        if col not in df.columns:
            raise ValueError(f"字段不存在: {col}")


def _element_text(value, config: TransformationConfig, marking_mode: str) -> str:
    if _is_missing(value):
        return ""
    quote = TEXT_MARKING_MODES[marking_mode]
    text = f"{quote}{value}{quote}"
    return f"{config.prefix}{text}{config.suffix}"


# ---------------------------------------------------------------- transformation

def row_to_column(df: pd.DataFrame, key_column: str, value_columns: List[str],
                  config: TransformationConfig) -> pd.DataFrame:
    """Aggregate rows sharing the same key; values of each value column are joined into one cell."""
    config.validate()
    _check_columns(df, [key_column] + list(value_columns))
    if key_column in value_columns:
        raise ValueError("聚合键字段不能同时作为值字段。")
    token = config.delimiter + config.connector
    records = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        record = {key_column: key}
        for col in value_columns:
            items = [_element_text(v, config, "none") for v in group[col]]
            record[col] = token.join(item for item in items if item != "")
        records.append(record)
    return pd.DataFrame(records, columns=[key_column] + list(value_columns))


def column_to_row(df: pd.DataFrame, columns: List[str], config: TransformationConfig) -> pd.DataFrame:
    """Row-by-row mode: each row becomes one text line joined with a comma (always)."""
    config.validate()
    _check_columns(df, columns)
    token = COLUMN_TO_ROW_DELIMITER + config.connector
    lines = []
    for _, row in df[columns].iterrows():
        items = [_element_text(row[c], config, config.textMarkingMode) for c in columns]
        lines.append(token.join(items))
    return pd.DataFrame({CONVERTED_COLUMN: lines})


# ---------------------------------------------------------------- formatting

def apply_value_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    _check_columns(df, [column])
    out = df.copy()

    def lookup(v):
        if _is_missing(v):
            return v
        candidates = [str(v)]
        if isinstance(v, float) and v.is_integer():
            candidates.append(str(int(v)))
        for key in candidates:
            if key in mapping:
                return mapping[key]
        return v

    out[column] = out[column].map(lookup)
    return out


def format_numeric_column(df: pd.DataFrame, column: str, decimal_places: int = 2,
                          format_type: str = "decimal") -> pd.DataFrame:
    if format_type not in NUMERIC_FORMAT_TYPES:
        raise ValueError(f"不支持的数值格式类型: {format_type}")
    if not 0 <= decimal_places <= 15:
        raise ValueError("小数位数必须在 0 到 15 之间。")
    out = df.copy()
    values = analysis.to_numeric_series(out, column)

    def fmt(v):
        if pd.isna(v):
            return ""
        if format_type == "decimal":
            return f"{v:.{decimal_places}f}"
        if format_type == "percent":
            return f"{v * 100:.{decimal_places}f}%"
        return f"{v:.{decimal_places}e}"

    out[column] = values.map(fmt)
    return out


def standardize_dates(df: pd.DataFrame, column: str, target_format: str = "iso8601") -> pd.DataFrame:
    if target_format not in DATE_TARGET_FORMATS:
        raise ValueError("目前仅支持 ISO 8601 日期格式 (YYYY-MM-DD)。")
    _check_columns(df, [column])
    out = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(out[column], errors="coerce")
    formatted = parsed.dt.strftime("%Y-%m-%d")
    out[column] = formatted.where(parsed.notna(), out[column])
    return out


_STRING_FUNCS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "trim": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
}


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式: {mode}")
    _check_columns(df, [column])
    func = _STRING_FUNCS[mode]
    out = df.copy()
    out[column] = out[column].map(lambda v: v if _is_missing(v) else func(str(v)))
    return out


def apply_format_rules(df: pd.DataFrame, rules: FormatRules) -> pd.DataFrame:
    out = df.copy()
    for col, mapping in rules.value_mappings.items():
        if col in out.columns:
            out = apply_value_mapping(out, col, mapping)
    for col, (places, fmt) in rules.numeric_rules.items():
        if col in out.columns:
            out = format_numeric_column(out, col, places, fmt)
    for col, target in rules.date_rules.items():
        if col in out.columns:
            out = standardize_dates(out, col, target)
    for col, mode in rules.string_rules.items():
        if col in out.columns:
            out = process_strings(out, col, mode)
    return out


# ---------------------------------------------------------------- cleaning

def _check_numeric_field(df: pd.DataFrame, column: str) -> None:
    _check_columns(df, [column])
    if not analysis.is_numeric_column(df, column):
        raise ValueError("缺失值填充仅适用于数值字段。")


def _first_most_common(values: pd.Series):
    """Most frequent non-missing value; ties resolved by first occurrence (as statistics.mode)."""
    non_null = values.dropna().tolist()
    if not non_null:
        return None
    counts = Counter(non_null)  # insertion-ordered: first occurrence first
    best_value = None
    best_count = -1
    for value, count in counts.items():
        if count > best_count:
            best_value, best_count = value, count
    return best_value


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values with mean / median (numerical fields) or mode (most frequent value)."""
    if method not in MISSING_FILL_METHODS:
        raise ValueError(f"不支持的填充方式: {method}，可选 mean/median/mode。")
    _check_columns(df, [column])
    out = df.copy()
    original = df[column]
    if method == "mode":
        fill = _first_most_common(original)
        if fill is None:
            raise ValueError("该字段没有有效数据，无法计算众数填充值。")
        out[column] = original.fillna(fill)
        return out
    _check_numeric_field(df, column)
    values = analysis.to_numeric_series(out, column)
    if method == "mean":
        fill = values.mean()
    else:
        fill = values.median()
    if pd.isna(fill):
        raise ValueError("该字段没有有效数值，无法计算填充值。")
    out[column] = values.fillna(fill)
    return out


def fill_missing_custom(df: pd.DataFrame, column: str, value: float) -> pd.DataFrame:
    _check_numeric_field(df, column)
    out = df.copy()
    values = analysis.to_numeric_series(out, column)
    out[column] = values.fillna(float(value))
    return out


def drop_missing_records(df: pd.DataFrame) -> pd.DataFrame:
    return df.dropna().reset_index(drop=True)


def missing_record_stats(df: pd.DataFrame) -> Dict[str, float]:
    """Missing statistics on the record dimension only."""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": total - with_missing,
        "missing_record_ratio": (with_missing / total) if total else 0.0,
    }


def handle_outliers(df: pd.DataFrame, column: str, handling: str) -> pd.DataFrame:
    """Mark IQR outliers or replace them (missing / median / clipped to IQR bounds)."""
    if handling not in OUTLIER_HANDLINGS:
        raise ValueError(f"不支持的异常值处理方式: {handling}")
    out = df.copy()
    mask = analysis.iqr_mask(out, column)
    if handling == "mark":
        out[f"{column}_outlier"] = mask
        return out
    values = analysis.to_numeric_series(out, column)
    if handling == "replace_missing":
        out[column] = values.mask(mask)
    elif handling == "replace_median":
        out[column] = values.mask(mask, values.median())
    else:
        lower, upper = analysis.iqr_bounds(values)
        out[column] = values.clip(lower=lower, upper=upper)
    return out


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Z-score conversion; adds '<col>_zscore' and a flag '<col>_zscore_outlier' for |z| > threshold."""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须为正数。")
    out = df.copy()
    values = analysis.to_numeric_series(out, column)
    mean = values.mean()
    std = values.std()
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=values.index)
    else:
        z = (values - mean) / std
    out[f"{column}_zscore"] = z
    out[f"{column}_zscore_outlier"] = z.abs() > threshold
    return out
