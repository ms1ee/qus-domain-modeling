"""Data format operations, missing-value handling and outlier treatment."""

from __future__ import annotations

import os
import re
import warnings
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from analysis import (
    iqr_bounds,
    outlier_mask_iqr,
    outlier_mask_zscore,
    to_numeric_series,
    zscore_series,
)
from data_io import DATE_TYPE, NUMERIC_TYPE, infer_column_type

DELIMITERS = (",", ";", " ", "\t")
TEXT_MARKS = {"single": "'", "double": '"', "none": ""}
DATE_FORMATS = {
    "iso": "%Y-%m-%d",
    "iso_datetime": "%Y-%m-%dT%H:%M:%S",
    "slash": "%Y/%m/%d",
    "chinese": "%Y年%m月%d日",
}
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMBER_MODES = ("decimal", "percent", "scientific")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_STRATEGIES = ("median", "mean", "bound")
_SPECIAL_CHARS = re.compile(r"[^\w\s]|_")


# ------------------------------------------------------------------ helpers

def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    _check_column(df, column)
    if infer_column_type(df[column]) != NUMERIC_TYPE:
        raise ValueError(f"字段 “{column}” 不是数值型字段。")


def _ratio(count: int, total: int) -> str:
    return f"{count / total * 100:.2f}%" if total else "0.00%"


# ------------------------------------------------------- missing values

def missing_summary(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, int]:
    """Return (field-level table, record-level table, number of records with any missing value)."""
    total = len(df)
    field_rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        field_rows.append({
            "字段名": str(column),
            "缺失数量": missing,
            "缺失比例": _ratio(missing, total),
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数量", "缺失比例"])

    per_record = df.isna().sum(axis=1)
    counts = per_record.value_counts().sort_index()
    record_df = pd.DataFrame({
        "缺失字段数": counts.index.astype(int),
        "记录数": counts.values.astype(int),
        "占比": [_ratio(int(c), total) for c in counts.values],
    }, columns=["缺失字段数", "记录数", "占比"])
    affected = int((per_record > 0).sum())
    return field_df, record_df, affected


def _custom_value(series: pd.Series, raw: str):
    if pd.api.types.is_numeric_dtype(series):
        try:
            return float(raw)
        except ValueError as exc:
            raise ValueError(f"自定义填充值 “{raw}” 不是有效数值。") from exc
    if pd.api.types.is_datetime64_any_dtype(series):
        parsed = pd.to_datetime(raw, errors="coerce")
        if pd.isna(parsed):
            raise ValueError(f"自定义填充值 “{raw}” 不是有效日期。")
        return parsed
    return raw


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Handle missing values of one column.

    method:
      "mean"            - fill with mean (numerical fields)
      "median"          - fill with median (numerical fields)
      "mode"            - fill with mode
      "custom:<value>"  - fill with a user-provided value
      "drop"            - delete records whose value in `column` is missing
    Returns the processed copy of df.
    """
    _check_column(df, column)
    if not isinstance(method, str):
        raise TypeError("填充方法必须为字符串。")
    key = method.strip()
    lowered = key.lower()
    result = df.copy()
    series = result[column]

    if lowered.startswith("custom:"):
        raw = key[len("custom:"):]
        if raw == "":
            raise ValueError("自定义填充值不能为空。")
        result[column] = series.fillna(_custom_value(series, raw))
    elif lowered in ("mean", "median"):
        if infer_column_type(series) != NUMERIC_TYPE:
            raise ValueError("均值/中位数填充仅适用于数值型字段。")
        numeric = pd.to_numeric(series, errors="coerce")
        fill = numeric.mean() if lowered == "mean" else numeric.median()
        if pd.isna(fill):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = numeric.fillna(fill)
    elif lowered == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效数据，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif lowered in ("drop", "delete"):
        result = result.dropna(subset=[column]).reset_index(drop=True)
    else:
        raise ValueError("不支持的填充方法，可选：mean、median、mode、drop 或 custom:<值>。")
    return result


def drop_rows_with_missing(df: pd.DataFrame) -> pd.DataFrame:
    """Delete every record that contains at least one missing value."""
    return df.dropna().reset_index(drop=True)


# ------------------------------------------------- row / column transformation

def detect_delimiter(series: pd.Series) -> str:
    """Automatically recognise the most frequent delimiter (comma/semicolon/space/Tab)."""
    counts = {d: 0 for d in DELIMITERS}
    for value in series.dropna().astype(str):
        for delimiter in DELIMITERS:
            counts[delimiter] += value.count(delimiter)
    best = max(DELIMITERS, key=lambda d: counts[d])
    if counts[best] == 0:
        raise ValueError("无法自动识别分隔符，请手动指定分隔符。")
    return best


def resolve_delimiter(series: pd.Series, delimiter: str) -> str:
    if delimiter == "auto":
        return detect_delimiter(series)
    if delimiter in DELIMITERS:
        return delimiter
    raise ValueError("不支持的分隔符，可选：自动识别、逗号、分号、空格、Tab。")


def row_to_column(df: pd.DataFrame, key_columns, value_column: str,
                  connector: str = ", ", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-to-column conversion: values of `value_column` sharing the same key(s)
    are merged into one cell, joined by `connector`, each wrapped by prefix/suffix."""
    keys = list(key_columns)
    if not keys:
        raise ValueError("请至少指定一个聚合键字段。")
    for column in keys + [value_column]:
        _check_column(df, column)
    if value_column in keys:
        raise ValueError("值字段不能与聚合键字段相同。")

    def join_values(values: pd.Series) -> str:
        items = [f"{prefix}{v}{suffix}" for v in values.dropna()]
        return connector.join(items)

    grouped = df.groupby(keys, sort=False, dropna=False)[value_column].apply(join_values)
    result = grouped.reset_index()
    return result.rename(columns={value_column: f"{value_column}_合并"})


def column_to_row(df: pd.DataFrame, column: str, delimiter: str = "auto",
                  text_mark: str = "none", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Column-to-row conversion: each delimited item becomes its own row.

    delimiter: "auto", ",", ";", " " or "\\t".
    text_mark: "single" (single quotes), "double" (double quotes) or "none".
    prefix/suffix are added around every item.
    """
    _check_column(df, column)
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式仅支持 single、double 或 none。")
    delim = resolve_delimiter(df[column], delimiter)
    mark = TEXT_MARKS[text_mark]
    columns = list(df.columns)
    records = []
    for _, row in df.iterrows():
        value = row[column]
        if pd.isna(value):
            continue
        for item in str(value).split(delim):
            item = item.strip()
            if not item:
                continue
            new_row = {c: row[c] for c in columns}
            new_row[column] = f"{prefix}{mark}{item}{mark}{suffix}"
            records.append(new_row)
    return pd.DataFrame(records, columns=columns)


# ----------------------------------------------------------- data formatting

def load_mapping_file(path: str) -> Dict[str, str]:
    """Load an enumerated-value mapping table: first column = original, second column = new value."""
    cleaned = (path or "").strip().strip('"').strip("'")
    if not cleaned:
        raise ValueError("映射表路径不能为空。")
    if not os.path.isfile(cleaned):
        raise FileNotFoundError(f"映射表文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(cleaned, header=0, dtype=str)
    elif ext == ".csv":
        table = pd.read_csv(cleaned, dtype=str, encoding="utf-8-sig")
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    key_column = table.columns[0]
    table = table.iloc[:, :2].dropna(subset=[key_column])
    mapping: Dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射规则。")
    return mapping


def apply_value_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using the mapping; unmapped values are kept."""
    _check_column(df, column)
    result = df.copy()

    def replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(replace)
    return result


def format_numeric(df: pd.DataFrame, column: str, mode: str = "decimal",
                   decimals: int = 2) -> pd.DataFrame:
    """Numerical formatting: decimal places, percentage or scientific notation."""
    _require_numeric(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError("数值格式化方式仅支持 decimal、percent 或 scientific。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须为 0 至 10 之间的整数。")
    result = df.copy()
    numeric = to_numeric_series(df, column)
    if mode == "decimal":
        result[column] = numeric.round(decimals)
    elif mode == "percent":
        result[column] = numeric.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = numeric.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """Standardise dates to ISO 8601 or to a custom strftime format.

    Values that cannot be parsed as dates are kept unchanged.
    """
    _check_column(df, column)
    fmt = DATE_FORMATS.get(date_format, date_format)
    if not fmt:
        raise ValueError("日期格式不能为空。")
    try:
        pd.Timestamp(2024, 1, 2).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{fmt}") from exc
    result = df.copy()
    original = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def string_process(df: pd.DataFrame, column: str, mode: str = "strip") -> pd.DataFrame:
    """String processing: case conversion, space removal, special-character filtering."""
    _check_column(df, column)
    funcs = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "strip": str.strip,
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: _SPECIAL_CHARS.sub("", s),
    }
    if mode not in funcs:
        raise ValueError("字符串处理方式不支持，可选：upper、lower、title、strip、remove_spaces、filter_special。")
    func = funcs[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


# ------------------------------------------------------------ outlier treatment

def _outlier_mask(df: pd.DataFrame, column: str, method: str, threshold: float) -> pd.Series:
    _require_numeric(df, column)
    if method == "iqr":
        return outlier_mask_iqr(df, column)
    if method == "zscore":
        return outlier_mask_zscore(df, column, threshold)
    raise ValueError("异常值检测方法仅支持 iqr 或 zscore。")


def mark_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                  threshold: float = 3.0) -> pd.DataFrame:
    """Add an outlier flag column (and a Z-score column for the zscore method)."""
    mask = _outlier_mask(df, column, method, threshold)
    result = df.copy()
    result[f"{column}_异常标记"] = mask
    if method == "zscore":
        result[f"{column}_Z分数"] = zscore_series(df, column)
    return result


def replace_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                     threshold: float = 3.0, strategy: str = "median") -> pd.DataFrame:
    """Replace outliers by median / mean of normal values, or clip them to the boundary."""
    if strategy not in OUTLIER_STRATEGIES:
        raise ValueError("替换策略仅支持 median、mean 或 bound。")
    mask = _outlier_mask(df, column, method, threshold)
    result = df.copy()
    if not mask.any():
        return result
    numeric = to_numeric_series(df, column)
    inliers = numeric[~mask].dropna()
    if strategy == "median":
        new_values = numeric.where(~mask, inliers.median())
    elif strategy == "mean":
        new_values = numeric.where(~mask, inliers.mean())
    else:
        if method == "iqr":
            _, _, lower, upper = iqr_bounds(numeric)
        else:
            clean = numeric.dropna()
            mean = float(clean.mean())
            std = float(clean.std())
            lower, upper = mean - threshold * std, mean + threshold * std
        new_values = numeric.where(~mask, numeric.clip(lower, upper))
    result[column] = new_values
    return result
