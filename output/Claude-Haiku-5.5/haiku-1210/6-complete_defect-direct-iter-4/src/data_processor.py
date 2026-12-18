"""Data cleaning, formatting and rule handling: missing values, outliers, Z-score,
enumerated value replacement, numeric/date/string formatting."""
from __future__ import annotations

import os
import re
import warnings
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from analysis import (
    ensure_column,
    iqr_bounds,
    outlier_mask_iqr,
    require_numerical,
    to_numeric_series,
)

# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

MISSING_FILL_METHODS = {
    "mean": "均值填充",
    "median": "中位数填充",
    "mode": "众数填充",
    "zero": "填充为 0",
    "ffill": "前值填充",
    "bfill": "后值填充",
}


def missing_by_field(df: pd.DataFrame) -> pd.DataFrame:
    """Missing count and ratio for each field."""
    total = len(df)
    missing = df.isna().sum()
    ratios = [round(int(m) / total * 100, 2) if total else 0.0 for m in missing.values]
    return pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": missing.values.astype(int),
        "缺失比例(%)": ratios,
    })


def missing_by_record(df: pd.DataFrame) -> pd.DataFrame:
    """Records (rows) containing at least one missing value."""
    field_count = df.shape[1]
    missing_count = df.isna().sum(axis=1)
    ratios = [round(int(m) / field_count * 100, 2) if field_count else 0.0
              for m in missing_count.values]
    result = pd.DataFrame({
        "行号": np.arange(1, len(df) + 1),
        "缺失字段数": missing_count.values.astype(int),
        "缺失比例(%)": ratios,
    })
    return result[result["缺失字段数"] > 0].reset_index(drop=True)


def drop_missing_rows(df: pd.DataFrame, columns: Optional[List] = None) -> pd.DataFrame:
    """Delete records with missing values (in all columns or only the given ones)."""
    if columns:
        for col in columns:
            ensure_column(df, col)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """Fill missing values of a column and return the filled DataFrame (a copy).

    method: one of mean, median, mode, zero, ffill, bfill.
    """
    ensure_column(df, column)
    if method not in MISSING_FILL_METHODS:
        raise ValueError(f"不支持的填充方法: {method}")
    result = df.copy()
    series = result[column]

    if method in ("mean", "median"):
        require_numerical(series, column)
        values = to_numeric_series(series)
        fill_value = values.mean() if method == "mean" else values.median()
        if pd.isna(fill_value):
            raise ValueError(f"字段 '{column}' 没有有效数值，无法计算填充值")
        result[column] = values.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有有效值，无法计算众数")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


# ---------------------------------------------------------------------------
# Outliers and Z-score
# ---------------------------------------------------------------------------

OUTLIER_ACTIONS = {
    "mark": "添加异常标记列",
    "cap": "截断为 IQR 边界",
    "median": "替换为中位数",
    "null": "替换为空值",
}


def handle_outliers(df: pd.DataFrame, column: str, action: str) -> pd.DataFrame:
    """Mark or replace IQR outliers of a numerical column."""
    ensure_column(df, column)
    require_numerical(df[column], column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式: {action}")

    result = df.copy()
    values = to_numeric_series(result[column])
    mask = outlier_mask_iqr(result, column)

    if action == "mark":
        result[f"{column}_异常标记"] = np.where(mask, "异常", "正常")
    elif action == "cap":
        valid = values.dropna()
        if valid.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值")
        lower, upper = iqr_bounds(valid)
        result[column] = values.clip(lower, upper)
    elif action == "median":
        valid = values.dropna()
        if valid.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值")
        result[column] = values.where(~mask, valid.median())
    elif action == "null":
        result[column] = values.mask(mask)
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Add a Z-score normalized column named '<column>_Z分数'."""
    ensure_column(df, column)
    require_numerical(df[column], column)
    result = df.copy()
    values = to_numeric_series(result[column])
    if values.dropna().empty:
        raise ValueError(f"字段 '{column}' 没有有效数值")
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        z_values = values * 0.0
    else:
        z_values = (values - mean) / std
    result[f"{column}_Z分数"] = z_values
    return result


# ---------------------------------------------------------------------------
# Enumerated value replacement
# ---------------------------------------------------------------------------

def _read_csv_any(path: str) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, encoding="gbk")


def load_mapping_file(path: str) -> Dict[str, str]:
    """Load a key-value mapping table: first column = original value, second = new value."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        frame = pd.read_excel(path, dtype=str)
    elif ext == ".csv":
        frame = _read_csv_any(path)
    else:
        raise ValueError("映射表仅支持 .xlsx / .xls / .csv 文件")
    if frame.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原始值、替换值")
    mapping: Dict[str, str] = {}
    for raw, new in zip(frame.iloc[:, 0], frame.iloc[:, 1]):
        if pd.isna(raw):
            continue
        mapping[str(raw).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系")
    return mapping


def _value_key(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key-value mapping. Unmapped values are kept."""
    ensure_column(df, column)
    normalized = {str(k).strip(): v for k, v in mapping.items()}
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return normalized.get(_value_key(value), value)

    result[column] = result[column].map(_replace)
    return result


# ---------------------------------------------------------------------------
# Numeric / date / string formatting
# ---------------------------------------------------------------------------

NUMERIC_FORMAT_MODES = {
    "fixed": "小数位数",
    "percent": "百分比",
    "scientific": "科学计数法",
}


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2, mode: str = "fixed") -> pd.DataFrame:
    """Format a numerical column by decimals, percentage or scientific notation."""
    ensure_column(df, column)
    require_numerical(df[column], column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式: {mode}")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数")

    result = df.copy()
    values = to_numeric_series(result[column])
    if mode == "fixed":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda x: np.nan if pd.isna(x) else f"{x * 100:.{decimals}f}%")
    else:
        result[column] = values.map(
            lambda x: np.nan if pd.isna(x) else f"{x:.{decimals}e}")
    return result


DATE_FORMATS = [
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y年%m月%d日",
    "%Y%m%d",
    "%Y-%m-%d %H:%M:%S",
]


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "%Y-%m-%d") -> pd.DataFrame:
    """Standardize date values to a given format. Unparseable values are kept unchanged."""
    ensure_column(df, column)
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt).astype(object)
    original = result[column].astype(object)
    result[column] = formatted.where(parsed.notna(), original)
    return result


_SPECIAL_CHARS_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\s]")
_ALL_SPACES_RE = re.compile(r"\s+")

STRING_MODES = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "strip": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "remove_special": "过滤特殊字符（保留字母、数字、汉字、空格）",
}

_STRING_FUNCS = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "strip": str.strip,
    "remove_spaces": lambda text: _ALL_SPACES_RE.sub("", text),
    "remove_special": lambda text: _SPECIAL_CHARS_RE.sub("", text),
}


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    ensure_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


# ---------------------------------------------------------------------------
# Format rules (applied on export or on demand)
# ---------------------------------------------------------------------------

def apply_format_rules(df: pd.DataFrame, rules: List[dict]) -> pd.DataFrame:
    """Apply a list of formatting rules and return a new DataFrame.

    Rule examples:
        {"kind": "numeric", "column": c, "mode": "fixed"|"percent"|"scientific", "decimals": 2}
        {"kind": "date", "column": c, "format": "%Y-%m-%d"}
        {"kind": "string", "column": c, "mode": "upper"|...}
        {"kind": "enum", "column": c, "mapping": {...}}
    """
    result = df
    for rule in rules:
        kind = rule.get("kind")
        column = rule.get("column")
        if kind == "numeric":
            result = format_numeric(result, column, rule.get("decimals", 2), rule.get("mode", "fixed"))
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("format", "%Y-%m-%d"))
        elif kind == "string":
            result = process_strings(result, column, rule["mode"])
        elif kind == "enum":
            result = replace_enum_values(result, column, rule["mapping"])
        else:
            raise ValueError(f"未知的格式化规则类型: {kind}")
    return result


def describe_rule(rule: dict) -> str:
    """Human-readable description of a formatting rule."""
    kind = rule.get("kind")
    column = rule.get("column")
    if kind == "numeric":
        mode = NUMERIC_FORMAT_MODES.get(rule.get("mode", "fixed"), rule.get("mode"))
        return f"数值格式化[{column}]: {mode}, 小数位 {rule.get('decimals', 2)}"
    if kind == "date":
        return f"日期标准化[{column}]: {rule.get('format', '%Y-%m-%d')}"
    if kind == "string":
        return f"字符串处理[{column}]: {STRING_MODES.get(rule.get('mode'), rule.get('mode'))}"
    if kind == "enum":
        return f"枚举值替换[{column}]: {len(rule.get('mapping', {}))} 条映射"
    return f"未知规则: {kind}"
