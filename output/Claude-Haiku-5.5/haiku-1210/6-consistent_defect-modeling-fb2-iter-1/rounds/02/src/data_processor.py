"""数据格式化、缺失值处理与异常值处理模块。"""
from __future__ import annotations

import re
import warnings
from typing import Dict, List, Optional

import pandas as pd

import analysis
from analysis import detect_data_type, to_numeric_series
from models import FormattingRule

NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("none", "upper", "lower", "title", "no_space", "filter_special")
OUTLIER_HANDLING = ("mark", "clip", "median", "remove")
DATE_OUTPUT_FORMAT = "%Y-%m-%d"  # ISO 8601


# ---------------------------------------------------------------- 缺失值处理

def _most_frequent(values: pd.Series):
    """返回出现次数最多的值；次数相同时取最先出现的值。"""
    valid = values.dropna()
    counts = valid.value_counts()
    best = None
    best_count = -1
    for value in pd.unique(valid):
        count = int(counts[value])
        if count > best_count:
            best, best_count = value, count
    return best


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """填充缺失值。
    method 取值：'mean'（均值）、'median'（中位数）、'mode'（众数）、'custom:<数值>'（自定义值）。
    mean / median / custom 仅适用于数值型字段；mode 适用于任意字段类型。返回填充后的新 DataFrame。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    method_text = str(method).strip()
    lowered = method_text.lower()
    is_numerical = detect_data_type(df[column]) == "numerical"

    if lowered == "mode":
        if df[column].notna().sum() == 0:
            raise ValueError("该字段全部为缺失值，无法计算填充值。")
        values = to_numeric_series(df, column) if is_numerical else df[column]
        fill_value = _most_frequent(values)
        result = df.copy()
        result[column] = values.fillna(fill_value)
        return result

    if not is_numerical:
        raise ValueError("缺失值填充仅适用于数值型字段。")
    values = to_numeric_series(df, column)

    if lowered.startswith("custom:"):
        raw = method_text.split(":", 1)[1].strip()
        try:
            fill_value = float(raw)
        except ValueError:
            raise ValueError("自定义填充值必须为数值。")
    else:
        if values.notna().sum() == 0:
            raise ValueError("该字段全部为缺失值，无法计算填充值。")
        if lowered == "mean":
            fill_value = values.mean()
        elif lowered == "median":
            fill_value = values.median()
        else:
            raise ValueError(f"不支持的填充方法：{method}")

    result = df.copy()
    result[column] = values.fillna(fill_value)
    return result


def delete_missing_rows(df: pd.DataFrame, columns: Optional[List] = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为空时检查所有字段。"""
    subset = list(columns) if columns else None
    return df.dropna(subset=subset).reset_index(drop=True)


def missing_summary(df: pd.DataFrame) -> Dict[str, object]:
    """按记录维度统计缺失情况。"""
    total = int(len(df))
    missing_rows = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "总记录数": total,
        "含缺失值记录数": missing_rows,
        "完整记录数": total - missing_rows,
        "含缺失值记录比例": round(missing_rows / total, 4) if total else 0.0,
    }


# ---------------------------------------------------------------- 异常值与标准化

def handle_outliers(df: pd.DataFrame, column: str, handling: str) -> pd.DataFrame:
    """IQR 异常值处理。handling: mark（标记）、clip（截断到边界）、median（替换为中位数）、remove（删除）。"""
    if handling not in OUTLIER_HANDLING:
        raise ValueError(f"不支持的异常值处理方式：{handling}")
    mask = analysis.outlier_mask_iqr(df, column)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_是否异常"] = mask
    elif handling == "remove":
        result = df.loc[~mask].reset_index(drop=True)
    else:
        values = to_numeric_series(df, column)
        if handling == "clip":
            lower, upper = analysis.iqr_bounds(df, column)
            result[column] = values.clip(lower, upper)
        else:
            result[column] = values.mask(mask, values.median())
    return result


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Z-score 标准化，新增 <字段>_zscore 列，并按阈值标记 <字段>_zscore_异常 列。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = to_numeric_series(df, column)
    mean = values.mean()
    std = values.std(ddof=0)
    result = df.copy()
    if pd.notna(std) and std > 0:
        z = (values - mean) / std
    else:
        z = values * 0.0
    result[f"{column}_zscore"] = z.round(6)
    result[f"{column}_zscore_异常"] = z.abs() > threshold
    return result


# ---------------------------------------------------------------- 格式化

def parse_mapping_text(text: str) -> Dict[str, str]:
    """解析 '原值=新值' 形式的映射文本，多个映射以英文或中文逗号、分号分隔。"""
    mapping: Dict[str, str] = {}
    for item in re.split(r"[,，;；]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射格式错误：'{item}'，应为 原值=新值。")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射关系不能为空。")
    return mapping


def _mapping_key(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def apply_enum_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：将字段中匹配原值的内容替换为新值。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(_mapping_key(value), value)

    result = df.copy()
    result[column] = df[column].map(_map)
    return result


def format_numeric(df: pd.DataFrame, columns, decimal_places: int, number_format: str) -> pd.DataFrame:
    """数值格式化：普通小数（保留位数）、百分比、科学计数法。"""
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{number_format}")
    result = df.copy()
    for col in columns:
        values = to_numeric_series(df, col)
        if number_format == "decimal":
            result[col] = values.round(decimal_places)
        elif number_format == "percent":
            result[col] = values.map(
                lambda v, d=decimal_places: v if pd.isna(v) else f"{v * 100:.{d}f}%")
        else:
            result[col] = values.map(
                lambda v, d=decimal_places: v if pd.isna(v) else f"{v:.{d}e}")
    return result


def standardize_dates(df: pd.DataFrame, columns) -> pd.DataFrame:
    """日期标准化为 ISO 8601（YYYY-MM-DD）；无法解析的值保留原样。"""
    result = df.copy()
    for col in columns:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(df[col], errors="coerce")
        formatted = parsed.dt.strftime(DATE_OUTPUT_FORMAT)
        result[col] = formatted.where(parsed.notna(), df[col])
    return result


def _apply_string_mode(value, mode: str):
    if pd.isna(value):
        return value
    text = str(value)
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "no_space":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^\w\s]", "", text)
    return text


def process_strings(df: pd.DataFrame, columns, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    result = df.copy()
    for col in columns:
        result[col] = df[col].map(lambda v, m=mode: _apply_string_mode(v, m))
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理全部字段：数值字段格式化、日期字段标准化、文本字段字符串处理、枚举值替换。"""
    result = df.copy()
    for col in list(df.columns):
        dtype = detect_data_type(df[col])
        if dtype == "numerical":
            result = format_numeric(result, [col], rule.decimal_places, rule.number_format)
        elif dtype == "date":
            result = standardize_dates(result, [col])
        elif dtype == "text" and rule.string_mode != "none":
            result = process_strings(result, [col], rule.string_mode)
    for col, mapping in rule.enum_mappings.items():
        if col in result.columns:
            result = apply_enum_mapping(result, col, mapping)
    return result
