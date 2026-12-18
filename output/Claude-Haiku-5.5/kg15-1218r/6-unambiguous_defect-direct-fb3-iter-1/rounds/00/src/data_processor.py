"""Data format operations, missing value handling, outlier handling and formatting."""

from __future__ import annotations

import os
import re
import warnings
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from analysis import iqr_bounds, outlier_mask, zscore_series
from data_io import NUMERIC_TYPE, infer_column_type

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill", "drop")
OUTLIER_ACTIONS = ("mark", "clip", "nan", "median")
NUMBER_MODES = ("number", "percent", "scientific")
DATE_FORMATS = {"iso_date": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "remove_special")
ROW_TO_COLUMN_MODES = ("pivot", "join")
QUOTE_CHARS = {"none": "", "double": '"', "single": "'"}
DELIMITER_CHARS = (",", ";", " ", "\t")

_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\s]")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method):
    """Handle missing values of a column.

    method: "mean" | "median" | "mode" | "zero" | "ffill" | "bfill" | "drop".
    "drop" deletes the records whose value in the column is missing.
    Returns the processed DataFrame (a new object).
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的缺失值处理方法：{method}")

    if method == "drop":
        return df.dropna(subset=[column]).reset_index(drop=True)

    result = df.copy()
    series = result[column]

    if method in ("mean", "median"):
        if infer_column_type(series) != NUMERIC_TYPE:
            raise ValueError("该字段不是数值型，无法使用均值或中位数填充。")
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.notna().sum() == 0:
            raise ValueError("该字段没有可用于计算的数值。")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        result[column] = numeric.fillna(float(fill_value))
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有可用于计算众数的数据。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def missing_value_statistics(df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Missing value statistics by field and by record."""
    total_rows = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        ratio = missing / total_rows if total_rows else 0.0
        field_rows.append({
            "字段名": str(col),
            "缺失数量": missing,
            "缺失比例": f"{ratio:.2%}",
        })
    by_field = pd.DataFrame(field_rows, columns=["字段名", "缺失数量", "缺失比例"])

    missing_per_row = df.isna().sum(axis=1)
    counts = missing_per_row.value_counts().sort_index()
    record_rows = []
    for missing_fields, record_count in counts.items():
        ratio = int(record_count) / total_rows if total_rows else 0.0
        record_rows.append({
            "缺失字段数": int(missing_fields),
            "记录数": int(record_count),
            "占比": f"{ratio:.2%}",
        })
    by_record = pd.DataFrame(record_rows, columns=["缺失字段数", "记录数", "占比"])
    return {"by_field": by_field, "by_record": by_record}


# ---------------------------------------------------------------------------
# Outliers and Z-score
# ---------------------------------------------------------------------------

def handle_outliers(df: pd.DataFrame, column: str, action: str,
                    method: str = "iqr", threshold: float = 3.0) -> pd.DataFrame:
    """Mark or replace outliers.

    action: "mark" (add boolean marker column), "clip" (cap to bounds),
            "nan" (replace with empty value), "median" (replace with median of normal values).
    """
    _check_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    mask = outlier_mask(df, column, method=method, threshold=threshold)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
        return result

    numeric = pd.to_numeric(result[column], errors="coerce")
    if action == "clip":
        if method == "iqr":
            lower, upper = iqr_bounds(numeric)
        else:
            valid = numeric.dropna()
            mean = float(valid.mean())
            std = float(valid.std(ddof=1))
            lower, upper = mean - threshold * std, mean + threshold * std
        result[column] = numeric.clip(lower, upper)
    else:
        result[column] = numeric
        if action == "nan":
            result.loc[mask, column] = np.nan
        else:
            normal_values = numeric[~mask].dropna()
            if normal_values.empty:
                raise ValueError("去除异常值后没有可用于计算中位数的数据。")
            result.loc[mask, column] = float(normal_values.median())
    return result


def add_zscore_column(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Add a Z-score normalized column named '<column>_zscore'."""
    _check_column(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = zscore_series(result[column])
    return result


# ---------------------------------------------------------------------------
# Row / column transformation
# ---------------------------------------------------------------------------

def detect_delimiter(series: pd.Series) -> Optional[str]:
    """Automatically detect the most frequent delimiter among comma, semicolon, space and Tab."""
    counts = {d: 0 for d in DELIMITER_CHARS}
    for value in series.dropna().astype(str).head(200):
        for d in counts:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def _split_cell(value, delimiter, quote, prefix, suffix) -> List[str]:
    if pd.isna(value):
        return []
    text = str(value)
    if delimiter is None:
        parts = [text]
    elif delimiter == " ":
        parts = text.split()
    else:
        parts = text.split(delimiter)
    parts = [p.strip() for p in parts if p.strip()]
    return [f"{quote}{prefix}{p}{suffix}{quote}" for p in parts]


def transform_row_to_column(df, key_columns, value_column, mode="pivot",
                            connector=",", prefix="", suffix=""):
    """Row-to-column conversion.

    mode "pivot": values of each key group are spread into columns value_1, value_2, ...
    mode "join":  values of each key group are merged into one cell using connector.
    prefix/suffix are applied to every value.
    """
    key_list = list(key_columns)
    if not key_list:
        raise ValueError("请至少选择一个聚合键字段。")
    for col in key_list + [value_column]:
        _check_column(df, col)
    if value_column in key_list:
        raise ValueError("值字段不能与聚合键字段相同。")
    if mode not in ROW_TO_COLUMN_MODES:
        raise ValueError(f"不支持的转换方式：{mode}")

    work = df[key_list + [value_column]].dropna(subset=key_list + [value_column]).copy()
    if work.empty:
        raise ValueError("没有可转换的有效数据。")
    work[value_column] = work[value_column].map(lambda v: f"{prefix}{v}{suffix}")

    if mode == "join":
        result = (
            work.groupby(key_list, sort=False)[value_column]
            .agg(lambda s: connector.join(s.tolist()))
            .reset_index()
            .rename(columns={value_column: f"{value_column}_合并"})
        )
        return result

    work["_序号"] = work.groupby(key_list, sort=False).cumcount() + 1
    wide = work.pivot(index=key_list, columns="_序号", values=value_column)
    wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
    return wide.reset_index()


def transform_column_to_row(df, column, delimiter=None, quote_mode="none",
                            prefix="", suffix="", connector=","):
    """Column-to-row conversion (row-by-row mode).

    Each cell is split by delimiter (auto-detected when None); every item becomes a new row
    with the other columns repeated. Items are wrapped with prefix/suffix and the chosen quote mark.
    A helper column '<column>_拼接' contains the items of the original cell joined by connector.
    """
    _check_column(df, column)
    if quote_mode not in QUOTE_CHARS:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    delim = delimiter if delimiter is not None else detect_delimiter(df[column])
    quote = QUOTE_CHARS[quote_mode]
    items = df[column].map(lambda v: _split_cell(v, delim, quote, prefix, suffix))
    result = df.copy()
    result[f"{column}_拼接"] = items.map(lambda lst: connector.join(lst))
    result[column] = items
    return result.explode(column).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def load_mapping_file(path: str) -> Dict[str, str]:
    """Load an enumerated value mapping table: each row is 原值,新值 (no header)."""
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        frame = pd.read_csv(path, header=None, dtype=str, encoding="utf-8-sig",
                            keep_default_na=False)
    elif ext in (".xlsx", ".xls"):
        frame = pd.read_excel(path, header=None, dtype=str)
    else:
        raise ValueError("映射表仅支持 .csv、.xlsx 或 .xls 格式。")
    if frame.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping: Dict[str, str] = {}
    for _, row in frame.iloc[:, :2].iterrows():
        key, value = row.iloc[0], row.iloc[1]
        if pd.isna(key) or str(key).strip() == "":
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def _lookup(value, mapping: Dict[str, str]):
    if pd.isna(value):
        return value
    candidates = [str(value).strip()]
    if isinstance(value, float) and value.is_integer():
        candidates.append(str(int(value)))
    for candidate in candidates:
        if candidate in mapping:
            return mapping[candidate]
    return value


def replace_enum_values(df, column, mapping):
    """Replace enumerated values of a column using a key-value mapping."""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].map(lambda v: _lookup(v, mapping))
    return result


def format_numeric(df, columns, decimals=2, mode="number"):
    """Numerical formatting: rounding, percentage or scientific notation."""
    if mode not in NUMBER_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    for col in columns:
        _check_column(result, col)
        numeric = pd.to_numeric(result[col], errors="coerce")
        if mode == "number":
            result[col] = numeric.round(decimals)
        elif mode == "percent":
            result[col] = numeric.map(
                lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
        else:
            result[col] = numeric.map(
                lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return result


def format_dates(df, column, date_format):
    """Standardize dates to a strftime format (e.g. ISO 8601 '%Y-%m-%d').

    Values that cannot be parsed are kept unchanged.
    """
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


def _string_transform(mode: str) -> Callable[[str], str]:
    if mode == "upper":
        return lambda s: s.upper()
    if mode == "lower":
        return lambda s: s.lower()
    if mode == "title":
        return lambda s: s.title()
    if mode == "strip":
        return lambda s: s.strip()
    if mode == "remove_spaces":
        return lambda s: re.sub(r"\s+", "", s)
    if mode == "remove_special":
        return lambda s: _SPECIAL_CHARS.sub("", s)
    raise ValueError(f"不支持的字符串处理模式：{mode}")


def process_strings(df, columns, mode):
    """String processing: case conversion, space removal, special character filtering."""
    func = _string_transform(mode)
    result = df.copy()
    for col in columns:
        _check_column(result, col)
        result[col] = result[col].map(lambda v: func(v) if isinstance(v, str) else v)
    return result
