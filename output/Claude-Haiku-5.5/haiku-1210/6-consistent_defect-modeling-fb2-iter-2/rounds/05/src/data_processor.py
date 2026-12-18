"""Data format operations, missing value handling, outlier handling and formatting rules."""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from analysis import check_column, iqr_bounds, numeric_values, zscore_bounds
from field_utils import (DATA_DATE, DATA_NUMERICAL, DATA_TEXT, infer_data_type,
                         parse_dates, to_numeric_series)

FILL_METHODS = ("mean", "median", "mode")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("upper", "lower", "title", "strip_spaces", "filter_special")
TEXT_MARKS = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}
OUTLIER_HANDLING = ("mark", "clip", "median", "remove")


@dataclass
class FormattingRule:
    """Formatting rules applied during export."""
    decimalPlaces: Optional[int] = None
    isPercentage: bool = False
    isScientificNotation: bool = False
    dateFormat: Optional[str] = None
    stringProcessingMode: Optional[str] = None

    def describe(self) -> str:
        parts = [
            f"小数位数: {self.decimalPlaces if self.decimalPlaces is not None else '不设置'}",
            f"百分比: {'是' if self.isPercentage else '否'}",
            f"科学计数法: {'是' if self.isScientificNotation else '否'}",
            f"日期格式: {self.dateFormat or '不设置'}",
            f"字符串处理: {self.stringProcessingMode or '不设置'}",
        ]
        return "；".join(parts)


def _to_text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ---------------------------------------------------------------- transformations

def row_to_column(df, key_column, value_column, delimiter=",", connector="",
                  prefix="", suffix="") -> pd.DataFrame:
    """Aggregate value_column per key into one row per key.

    Each value is wrapped as prefix+value+suffix; items are joined by
    delimiter+connector.
    """
    check_column(df, key_column)
    check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [prefix + _to_text(v) + suffix for v in group[value_column].dropna()]
        rows.append({key_column: key, value_column: (delimiter + connector).join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df, columns, connector="", prefix="", suffix="",
                  text_mark="none") -> pd.DataFrame:
    """Row-by-row mode: each row's selected values become one comma-separated string.

    The delimiter is always a comma. text_mark is one of none/single/double.
    """
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式仅支持 none、single、double。")
    for column in columns:
        check_column(df, column)
    left, right = TEXT_MARKS[text_mark]
    lines = []
    for _, row in df[list(columns)].iterrows():
        items = [prefix + left + _to_text(v) + right + suffix
                 for v in row.values if not pd.isna(v)]
        lines.append((","+connector).join(items))
    return pd.DataFrame({"result": lines})


# ---------------------------------------------------------------- enum mapping

def parse_mapping_text(text: str) -> dict:
    """Parse 'key=value' pairs separated by commas or semicolons."""
    if text is None or not text.strip():
        raise ValueError("映射内容不能为空。")
    mapping = {}
    for part in re.split(r"[,，;；]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射项格式错误：'{part}'，应为 原值=新值。")
        key, value = (x.strip() for x in part.split("=", 1))
        if key == "":
            raise ValueError(f"映射项的原值不能为空：'{part}'。")
        if key in mapping:
            raise ValueError(f"原值重复：'{key}'。")
        mapping[key] = value
    if not mapping:
        raise ValueError("映射内容不能为空。")
    return mapping


def replace_enum_values(df, column, mapping: dict) -> pd.DataFrame:
    check_column(df, column)
    result = df.copy()

    def replace(value):
        if pd.isna(value):
            return value
        return mapping.get(_to_text(value), value)

    result[column] = result[column].map(replace)
    return result


# ---------------------------------------------------------------- numeric / date / string formatting

def format_numeric(df, column, decimal_places=2, percentage=False, scientific=False) -> pd.DataFrame:
    check_column(df, column)
    if percentage and scientific:
        raise ValueError("百分比与科学计数法不能同时使用。")
    if decimal_places is not None and not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    result = df.copy()
    numeric = to_numeric_series(result[column])
    digits = 2 if decimal_places is None else decimal_places
    if scientific:
        result[column] = numeric.map(lambda v: None if pd.isna(v) else f"{v:.{digits}e}")
    elif percentage:
        result[column] = numeric.map(lambda v: None if pd.isna(v) else f"{v * 100:.{digits}f}%")
    elif decimal_places is not None:
        result[column] = numeric.round(decimal_places)
    else:
        result[column] = numeric
    return result


def standardize_dates(df, column, date_format="date") -> pd.DataFrame:
    """Standardize dates to ISO 8601: 'date' -> YYYY-MM-DD, 'datetime' -> YYYY-MM-DDTHH:MM:SS."""
    check_column(df, column)
    if date_format not in DATE_FORMATS:
        raise ValueError("日期格式仅支持 date（YYYY-MM-DD）或 datetime（YYYY-MM-DDTHH:MM:SS）。")
    result = df.copy()
    parsed = parse_dates(result[column])
    if parsed.isna().all() and result[column].notna().any():
        raise ValueError(f"字段 '{column}' 中没有可识别的日期值。")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result[column] = parsed.dt.strftime(DATE_FORMATS[date_format])
    return result


def _convert_string(value, mode: str):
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
    if mode == "filter_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fa5\s]", "", text)
    raise ValueError("不支持的字符串处理模式。")


def process_strings(df, column, mode: str) -> pd.DataFrame:
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    result = df.copy()
    result[column] = result[column].map(lambda v: _convert_string(v, mode))
    return result


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """Fill missing values of a numerical field.

    method: 'mean', 'median', 'mode', or 'custom:<number>'.
    For 'mode' with several equally frequent values, the one that appears first in the data is used.
    When the mode fill leaves no missing values and all observed values are integers,
    the column is returned with integer dtype.
    """
    check_column(df, column)
    if infer_data_type(df[column]) != DATA_NUMERICAL:
        raise ValueError(f"字段 '{column}' 不是数值字段，无法进行缺失值填充。")
    method_text = str(method).strip()
    lowered = method_text.lower()
    numeric = to_numeric_series(df[column])
    is_mode = False
    if lowered == "mean":
        fill = numeric.mean()
    elif lowered == "median":
        fill = numeric.median()
    elif lowered == "mode":
        is_mode = True
        valid = numeric.dropna()
        if valid.empty:
            raise ValueError("该字段没有可用的众数。")
        counts = valid.value_counts()
        top = counts.max()
        candidates = set(counts[counts == top].index)
        fill = next(v for v in valid if v in candidates)
    elif lowered.startswith("custom:"):
        raw = method_text[len("custom:"):].strip()
        try:
            fill = float(raw)
        except ValueError as exc:
            raise ValueError(f"自定义填充值必须为数值：'{raw}'。") from exc
    else:
        raise ValueError("填充方法仅支持 mean、median、mode 或 custom:<数值>。")
    if pd.isna(fill):
        raise ValueError("无法计算填充值（字段全部缺失）。")
    result = df.copy()
    filled = numeric.fillna(float(fill))
    if is_mode:
        valid = numeric.dropna()
        all_integers = bool((valid == valid.round()).all()) and float(fill).is_integer()
        if all_integers and not filled.isna().any():
            filled = filled.astype("int64")
    result[column] = filled
    return result


def missing_record_statistics(df) -> dict:
    """Missing statistics by record dimension only."""
    total = len(df)
    incomplete = int(df.isna().any(axis=1).sum())
    return {
        "total_records": total,
        "records_with_missing": incomplete,
        "complete_records": total - incomplete,
        "missing_record_ratio": round(incomplete / total, 4) if total else 0.0,
    }


def delete_missing_rows(df, columns=None) -> pd.DataFrame:
    if columns:
        for column in columns:
            check_column(df, column)
        return df.dropna(subset=list(columns)).copy()
    return df.dropna().copy()


# ---------------------------------------------------------------- outliers

def handle_outliers(df, column, method="iqr", handling="mark", zscore_threshold=3.0) -> pd.DataFrame:
    """Detect outliers with IQR or z-score and mark / clip / replace / remove them."""
    check_column(df, column)
    if handling not in OUTLIER_HANDLING:
        raise ValueError("异常值处理方式仅支持 mark、clip、median、remove。")
    values = numeric_values(df, column)
    if method == "iqr":
        lower, upper = iqr_bounds(values)
    elif method == "zscore":
        if zscore_threshold is None or zscore_threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        lower, upper = zscore_bounds(values, zscore_threshold)
    else:
        raise ValueError("异常检测方法仅支持 iqr 或 zscore。")
    numeric = to_numeric_series(df[column])
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_is_outlier"] = mask
    elif handling == "clip":
        result[column] = numeric.clip(lower=lower, upper=upper)
    elif handling == "median":
        result[column] = numeric.mask(mask, float(values.median()))
    else:
        result = result.loc[~mask].copy()
    return result


def zscore_normalize(df, column, threshold=None) -> pd.DataFrame:
    """Add a z-score normalized column; optionally flag |z| > threshold."""
    check_column(df, column)
    values = numeric_values(df, column)
    mean = float(values.mean())
    std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    numeric = to_numeric_series(df[column])
    result = df.copy()
    if std > 0:
        z = (numeric - mean) / std
    else:
        z = numeric * 0.0
    result[f"{column}_zscore"] = z
    if threshold is not None:
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        result[f"{column}_zscore_outlier"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result


# ---------------------------------------------------------------- formatting rules

def apply_formatting_rules(df, rule: FormattingRule) -> pd.DataFrame:
    """Apply a FormattingRule to every field whose type it applies to."""
    result = df.copy()
    for column in list(result.columns):
        dtype = infer_data_type(result[column])
        if dtype == DATA_NUMERICAL and (rule.isPercentage or rule.isScientificNotation
                                        or rule.decimalPlaces is not None):
            result = format_numeric(
                result, column,
                decimal_places=rule.decimalPlaces,
                percentage=rule.isPercentage and not rule.isScientificNotation,
                scientific=rule.isScientificNotation,
            )
        elif dtype == DATA_DATE and rule.dateFormat:
            result = standardize_dates(result, column, rule.dateFormat)
        elif dtype == DATA_TEXT and rule.stringProcessingMode:
            result = process_strings(result, column, rule.stringProcessingMode)
    return result
