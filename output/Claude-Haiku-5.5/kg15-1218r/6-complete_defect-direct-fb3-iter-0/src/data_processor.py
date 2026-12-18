"""Data formatting, row/column transformation, missing value handling and outlier processing."""

import json
import os
import re
import warnings

import numpy as np
import pandas as pd

from analysis import check_column, is_numeric_column, iqr_bounds, numeric_values


MISSING_FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
QUOTE_MARKS = {"single": ("'", "'"), "double": ('"', '"'), "none": ("", "")}
OUTLIER_ACTIONS = ("mark", "clip", "median", "remove")


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method):
    """
    Fill missing values of a column.

    method: "mean", "median", "mode", "zero", "ffill", "bfill".
    Returns the filled DataFrame (a copy).
    """
    check_column(df, column)
    if method not in MISSING_FILL_METHODS:
        raise ValueError(f"不支持的填充方法: {method}")

    result = df.copy()
    series = result[column]

    if method in ("mean", "median"):
        if not is_numeric_column(df, column):
            raise ValueError(f"字段 '{column}' 不是数值型，无法使用 {method} 填充")
        fill_value = series.mean() if method == "mean" else series.median()
        result[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            return result
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        if not is_numeric_column(df, column):
            raise ValueError(f"字段 '{column}' 不是数值型，无法填充为 0")
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def missing_value_stats(df):
    """Missing value statistics by field and by record."""
    total_records = len(df)
    by_field = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": df.isna().sum().values.astype(int),
        "缺失比例": df.isna().mean().values,
    })
    records_with_missing = int(df.isna().any(axis=1).sum())
    return {
        "by_field": by_field,
        "total_records": total_records,
        "records_with_missing": records_with_missing,
        "record_missing_ratio": (records_with_missing / total_records) if total_records else 0.0,
        "total_missing_cells": int(df.isna().sum().sum()),
    }


def delete_missing_values(df, columns=None, how="any"):
    """Delete records with missing values in the given columns (all columns if None)."""
    if how not in ("any", "all"):
        raise ValueError("删除方式必须为 any 或 all")
    if columns is not None:
        for column in columns:
            check_column(df, column)
    return df.dropna(subset=columns if columns else None, how=how).copy()


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def standardize_dates(df, column, fmt):
    """Convert date values in column to the strftime format fmt. Unparseable values are kept."""
    check_column(df, column)
    try:
        pd.Timestamp("2000-01-01").strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式: {fmt}") from exc

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def format_numeric(df, column, mode="decimal", decimals=2):
    """
    Format numerical values.

    mode: "decimal" (round to decimals, stays numeric),
          "percent" (e.g. 0.1234 -> 12.34%),
          "scientific" (e.g. 12345 -> 1.23e+04).
    """
    numeric_values(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError("数值格式模式必须为 decimal、percent 或 scientific")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数")

    result = df.copy()
    if mode == "decimal":
        result[column] = df[column].round(decimals)
        return result

    def _fmt(value):
        if pd.isna(value):
            return np.nan
        if mode == "percent":
            return f"{value * 100:.{decimals}f}%"
        return f"{value:.{decimals}e}"

    result[column] = df[column].map(_fmt)
    return result


def _lookup_mapping(mapping, value):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        return value
    key = "" if value is None else str(value)
    if key in mapping:
        return mapping[key]
    return value


def replace_enum(df, column, mapping):
    """Replace enumerated values of column according to the mapping dict."""
    check_column(df, column)
    if not isinstance(mapping, dict):
        raise ValueError("映射关系必须为字典")
    result = df.copy()
    result[column] = df[column].map(lambda v: _lookup_mapping(mapping, v))
    return result


def load_mapping_file(path):
    """Load a value mapping table from .json, .csv, .xlsx or .xls (first two columns: old, new)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("JSON 映射文件必须是键值对象")
        return {str(k): str(v) for k, v in data.items()}

    if ext == ".csv":
        table = pd.read_csv(path, dtype=str)
    elif ext == ".xlsx":
        table = pd.read_excel(path, dtype=str, engine="openpyxl")
    elif ext == ".xls":
        try:
            table = pd.read_excel(path, dtype=str)
        except ImportError as exc:
            raise ValueError("读取 .xls 映射文件需要 xlrd 库，请另存为 .xlsx 后重试") from exc
    else:
        raise ValueError("映射文件仅支持 .json、.csv、.xlsx 格式")

    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值")
    mapping = {}
    for row in table.iloc[:, :2].itertuples(index=False):
        old, new = row[0], row[1]
        if pd.isna(old):
            continue
        mapping[str(old)] = "" if pd.isna(new) else str(new)
    return mapping


def _transform_text(value, mode):
    if not isinstance(value, str):
        return value
    if mode == "upper":
        return value.upper()
    if mode == "lower":
        return value.lower()
    if mode == "title":
        return value.title()
    if mode == "trim":
        return value.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", value)
    if mode == "remove_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", value)
    return value


def process_strings(df, column, mode):
    """String processing: case conversion, space removal and special character filtering."""
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式: {mode}")
    result = df.copy()
    result[column] = df[column].map(lambda v: _transform_text(v, mode))
    return result


# ---------------------------------------------------------------------------
# Row / column transformation
# ---------------------------------------------------------------------------

def _as_list(columns):
    if isinstance(columns, (list, tuple)):
        return list(columns)
    return [columns]


def _cell_text(value):
    return "" if pd.isna(value) else str(value)


def row_to_column(df, key_cols, value_col, label_col=None, delimiter=",",
                  connector="", prefix="", suffix=""):
    """
    Row-to-column conversion: rows sharing the same key(s) are merged into one cell.

    Each element is prefix + [label + connector] + value + suffix; elements are joined by delimiter.
    """
    keys = _as_list(key_cols)
    if not keys:
        raise ValueError("请至少指定一个聚合键字段")
    for column in keys + [value_col] + ([label_col] if label_col else []):
        check_column(df, column)
    if df.empty:
        raise ValueError("数据为空，无法进行行转列")

    elements = []
    for _, row in df.iterrows():
        text = _cell_text(row[value_col])
        if label_col:
            element = f"{prefix}{_cell_text(row[label_col])}{connector}{text}{suffix}"
        else:
            element = f"{prefix}{text}{suffix}"
        elements.append(element)

    work = df[keys].copy()
    work["__element__"] = elements
    grouped = (
        work.groupby(keys, sort=False, dropna=False)["__element__"]
        .agg(lambda s: delimiter.join(s.tolist()))
        .reset_index()
    )
    grouped = grouped.rename(columns={"__element__": f"{value_col}_合并"})
    return grouped


def column_to_row(df, id_cols, value_cols, var_name="字段", value_name="值"):
    """Column-to-row conversion: selected value columns are unpivoted into rows."""
    id_cols = _as_list(id_cols) if id_cols else []
    value_cols = _as_list(value_cols)
    if not value_cols:
        raise ValueError("请至少选择一个需要展开的字段")
    for column in id_cols + value_cols:
        check_column(df, column)
    return pd.melt(
        df,
        id_vars=id_cols if id_cols else None,
        value_vars=value_cols,
        var_name=var_name,
        value_name=value_name,
    )


def rowwise_concat(df, columns, new_column, delimiter=",", connector="",
                   prefix="", suffix="", quote="none", include_label=False):
    """
    Row-by-row mode: build one string per row from the selected columns.

    quote: "single" | "double" | "none" text marking applied to each value.
    include_label: when True each element is column_name + connector + marked value.
    """
    columns = _as_list(columns)
    if not columns:
        raise ValueError("请至少选择一个参与拼接的字段")
    for column in columns:
        check_column(df, column)
    if quote not in QUOTE_MARKS:
        raise ValueError("文本标记方式必须为 single、double 或 none")
    left, right = QUOTE_MARKS[quote]

    texts = []
    for _, row in df.iterrows():
        parts = []
        for column in columns:
            part = f"{left}{_cell_text(row[column])}{right}"
            if include_label:
                part = f"{column}{connector}{part}"
            parts.append(part)
        texts.append(f"{prefix}{delimiter.join(parts)}{suffix}")

    result = df.copy()
    result[new_column] = texts
    return result


# ---------------------------------------------------------------------------
# Normalization and outlier handling
# ---------------------------------------------------------------------------

def zscore_normalize(df, column, new_column=None):
    """Z-score normalization. The result is stored in new_column (default: column_zscore)."""
    values = numeric_values(df, column)
    mean = float(values.mean())
    std = float(values.std())
    series = df[column].astype(float)
    if std is None or np.isnan(std) or std == 0:
        z_values = series * 0.0
    else:
        z_values = (series - mean) / std
    result = df.copy()
    result[new_column or f"{column}_zscore"] = z_values
    return result


def handle_outliers(df, column, action="mark"):
    """
    Outlier handling based on the IQR rule.

    action: "mark" (add boolean marker column), "clip" (replace with the IQR bounds),
            "median" (replace with median), "remove" (delete outlier records).
    """
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式必须为 mark、clip、median 或 remove")
    bounds = iqr_bounds(df, column)
    series = df[column]
    mask = series.lt(bounds["lower"]) | series.gt(bounds["upper"])

    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "clip":
        result[column] = series.clip(lower=bounds["lower"], upper=bounds["upper"])
    elif action == "median":
        median = float(series.median())
        result[column] = series.mask(mask, median)
    elif action == "remove":
        result = df[~mask].copy()
    return result


# ---------------------------------------------------------------------------
# Export format rules
# ---------------------------------------------------------------------------

def apply_format_rules(df, rules):
    """Apply recorded formatting rules to df and return the formatted copy."""
    result = df.copy()
    for rule in rules:
        rule_type = rule.get("type")
        column = rule.get("column")
        if column not in result.columns:
            raise KeyError(f"格式化规则中的字段不存在: {column}")
        if rule_type == "enum":
            result = replace_enum(result, column, rule["mapping"])
        elif rule_type == "number":
            result = format_numeric(result, column, rule["mode"], rule["decimals"])
        elif rule_type == "date":
            result = standardize_dates(result, column, rule["format"])
        elif rule_type == "string":
            result = process_strings(result, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则类型: {rule_type}")
    return result
