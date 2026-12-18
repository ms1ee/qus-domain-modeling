"""数据格式化与内容清洗模块。"""
import os
import re
import warnings
from datetime import datetime

import numpy as np
import pandas as pd

from src.analysis import iqr_bounds

MISSING_METHODS = ("mean", "median", "mode", "delete")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
OUTLIER_MODES = ("mark", "replace", "delete")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _check_numeric(df, column):
    _check_column(df, column)
    s = df[column]
    if not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法执行该操作。")


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method):
    """使用均值/中位数/众数填充缺失值，或删除含缺失值的记录（method='delete'）。"""
    _check_column(df, column)
    method = str(method).strip().lower()
    if method not in MISSING_METHODS:
        raise ValueError(f"不支持的缺失值处理方式: {method}")
    result = df.copy()
    if method == "delete":
        return result.dropna(subset=[column]).reset_index(drop=True)
    if method in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(result[column]):
            raise ValueError("均值/中位数填充仅适用于数值字段。")
        value = result[column].mean() if method == "mean" else result[column].median()
    else:
        modes = result[column].mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        value = modes.iloc[0]
    if pd.isna(value):
        raise ValueError("该字段全部为缺失值，无法计算填充值。")
    result[column] = result[column].fillna(value)
    return result


def fill_missing_custom(df, column, value):
    """使用用户自定义值填充缺失值。"""
    _check_column(df, column)
    result = df.copy()
    if pd.api.types.is_numeric_dtype(result[column]):
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError("数值字段的自定义填充值必须为数字。")
    result[column] = result[column].fillna(value)
    return result


def missing_statistics(df):
    """按字段与记录两个维度统计缺失情况。返回 (字段统计 DataFrame, 记录统计 dict)。"""
    total = len(df)
    ncols = df.shape[1]
    missing_counts = df.isna().sum().values
    rates = df.isna().mean().values if total else np.zeros(ncols)
    field_stats = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": [int(x) for x in missing_counts],
        "缺失率": [float(x) for x in rates],
    })
    records_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    summary = {
        "总记录数": total,
        "含缺失值记录数": records_with_missing,
        "完整记录数": total - records_with_missing,
        "记录缺失率": (records_with_missing / total) if total else 0.0,
    }
    return field_stats, summary


# ---------------------------------------------------------------------------
# 异常值处理与 Z-score
# ---------------------------------------------------------------------------

def handle_outliers_iqr(df, column, mode):
    """基于 IQR 边界处理异常值：mark 标记 / replace 截断到边界 / delete 删除。"""
    _check_numeric(df, column)
    if mode not in OUTLIER_MODES:
        raise ValueError(f"不支持的异常值处理方式: {mode}")
    lower, upper = iqr_bounds(df[column])
    mask = (df[column] < lower) | (df[column] > upper)
    if mode == "mark":
        result = df.copy()
        result[f"{column}_是否异常"] = mask.values
        return result
    if mode == "replace":
        result = df.copy()
        result[column] = df[column].clip(lower, upper)
        return result
    return df.loc[~mask].reset_index(drop=True)


def normalize_zscore(df, column, threshold):
    """计算 Z-score 标准化值，并依据阈值标记异常记录。"""
    _check_numeric(df, column)
    if threshold is None or float(threshold) <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    threshold = float(threshold)
    s = df[column].astype(float)
    std = s.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("该字段标准差为 0 或无有效数据，无法计算 Z-score。")
    z = (s - s.mean()) / std
    result = df.copy()
    result[f"{column}_zscore"] = z.values
    result[f"{column}_zscore异常"] = (z.abs() > threshold).values
    return result


# ---------------------------------------------------------------------------
# 数据格式化：枚举替换、数值、日期、字符串
# ---------------------------------------------------------------------------

def load_mapping_table(file_path):
    """读取映射表（第一列为原值，第二列为新值），返回字典。"""
    path = file_path.strip()
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        df = pd.read_csv(path, dtype=str)
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .xlsx/.xls/.csv 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值, 新值）。")
    df = df.iloc[:, :2].dropna(subset=[df.columns[0]])
    keys = df.iloc[:, 0].astype(str).str.strip()
    values = df.iloc[:, 1].fillna("").astype(str)
    mapping = dict(zip(keys, values))
    if not mapping:
        raise ValueError("映射表中没有有效记录。")
    return mapping


def replace_enum_values(df, column, mapping):
    """按映射表替换枚举值，未在映射表中的值保持不变。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping[str(v)] if (not pd.isna(v) and str(v) in mapping) else v
    )
    return result


def format_numbers(df, column, decimal_places, number_format):
    """数值格式化：小数位数(decimal)、百分比(percent)、科学计数法(scientific)。"""
    _check_numeric(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式: {number_format}")
    dp_val = int(decimal_places)
    if dp_val < 0 or dp_val > 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    result = df.copy()
    s = result[column]
    if number_format == "decimal":
        result[column] = s.astype(float).round(dp_val)
    elif number_format == "percent":
        result[column] = s.map(
            lambda v: np.nan if pd.isna(v) else f"{float(v):.{dp_val}%}"
        )
    else:
        result[column] = s.map(
            lambda v: np.nan if pd.isna(v) else f"{float(v):.{dp_val}e}"
        )
    return result


def standardize_dates(df, column, date_format):
    """日期标准化。date_format 为 'ISO' 时输出 YYYY-MM-DD，否则使用自定义 strftime 格式。
    返回 (结果 DataFrame, 无法解析的记录数)。"""
    _check_column(df, column)
    fmt = "%Y-%m-%d" if str(date_format).strip().upper() == "ISO" else str(date_format)
    try:
        datetime(2000, 1, 1).strftime(fmt)
    except ValueError as e:
        raise ValueError(f"日期格式无效: {e}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    invalid = int((parsed.isna() & df[column].notna()).sum())
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column].astype(object))
    return result, invalid


def process_strings(df, column, mode):
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    result = df.copy()
    s = result[column].astype(object)
    mask = s.notna()
    text = s[mask].astype(str)
    if mode == "upper":
        new = text.str.upper()
    elif mode == "lower":
        new = text.str.lower()
    elif mode == "title":
        new = text.str.title()
    elif mode == "trim":
        new = text.str.strip()
    elif mode == "remove_spaces":
        new = text.str.replace(r"\s+", "", regex=True)
    else:
        new = text.str.replace(r"[^\w\s]", "", regex=True)
    s.loc[mask] = new
    result[column] = s
    return result


def apply_formatting_rule(df, rule):
    """按已配置的格式化规则批量处理数据（用于导出时）。"""
    if not rule:
        return df.copy()
    result = df.copy()
    numeric_cols = [
        c for c in df.columns
        if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
    ]
    date_cols = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]
    text_cols = [c for c in df.columns if c not in numeric_cols and c not in date_cols]
    if rule.get("number_format"):
        places = rule.get("decimal_places", 2)
        for c in numeric_cols:
            result = format_numbers(result, c, places, rule["number_format"])
    if rule.get("date_format"):
        for c in date_cols:
            result, _ = standardize_dates(result, c, rule["date_format"])
    if rule.get("string_mode"):
        for c in text_cols:
            result = process_strings(result, c, rule["string_mode"])
    return result
