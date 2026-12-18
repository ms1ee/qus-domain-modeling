"""数据格式操作与内容清洗的核心处理函数（均返回新的 DataFrame，不修改原数据）。"""
import warnings
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from utils import TYPE_DATE, TYPE_NUMERIC, detect_field_type

FILL_METHOD_OPTIONS = [
    ("mean", "均值填充（数值型）"),
    ("median", "中位数填充（数值型）"),
    ("mode", "众数填充"),
    ("zero", "填充为 0"),
    ("ffill", "前向填充"),
    ("bfill", "后向填充"),
    ("constant", "自定义常量填充"),
]
FILL_METHODS = tuple(key for key, _ in FILL_METHOD_OPTIONS)

STRING_MODE_OPTIONS = [
    ("upper", "转换为大写"),
    ("lower", "转换为小写"),
    ("title", "首字母大写"),
    ("trim", "去除首尾空格并合并中间空格"),
    ("no_space", "去除所有空格"),
    ("filter_special", "过滤特殊字符（保留文字、数字、下划线与空白）"),
]

ISO_DATE_FORMAT = "%Y-%m-%d"


@dataclass
class FormattingRule:
    """格式化规则配置。"""
    decimal_places: int = 2
    percentage: bool = False
    scientific_notation: bool = False
    date_format: str = "ISO"
    string_processing_mode: str = "none"
    mapping: dict = field(default_factory=dict)
    mapping_column: str | None = None


def _ensure_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _to_numeric(series):
    return pd.to_numeric(series, errors="coerce")


def _ensure_numeric(series, column):
    numeric = _to_numeric(series)
    if numeric.notna().sum() < series.notna().sum():
        raise ValueError(f"字段「{column}」包含非数值数据，无法执行该操作。")
    return numeric


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段缺失值。

    method 可选：mean（均值）、median（中位数）、mode（众数）、
    zero（0）、ffill（前向填充）、bfill（后向填充）。
    返回填充后的新 DataFrame。
    """
    _ensure_column(df, column)
    method = str(method).strip().lower()
    if method not in FILL_METHODS or method == "constant":
        raise ValueError(f"不支持的填充方法：{method}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        numeric = _ensure_numeric(series, column)
        if numeric.notna().sum() == 0:
            raise ValueError(f"字段「{column}」全部为缺失值，无法计算统计量。")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        result[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError(f"字段「{column}」全部为缺失值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def fill_missing_with_constant(df, column, value):
    """使用用户指定的常量填充字段缺失值（数值字段会尝试转换为数值）。"""
    _ensure_column(df, column)
    result = df.copy()
    series = result[column]
    fill = value
    numeric = _to_numeric(series)
    if series.notna().sum() > 0 and numeric.notna().sum() == series.notna().sum():
        try:
            fill = float(value)
        except (TypeError, ValueError):
            fill = value
    result[column] = series.fillna(fill)
    return result


def delete_missing_rows(df, columns=None):
    """删除包含缺失值的记录（columns 为空时检查全部字段）。"""
    if columns:
        for column in columns:
            _ensure_column(df, column)
    return df.dropna(subset=columns or None).reset_index(drop=True)


def missing_value_statistics(df):
    """缺失值统计：数据集缺失率、受影响记录数、字段级缺失汇总。"""
    total_cells = df.size
    missing_cells = int(df.isna().sum().sum())
    dataset_ratio = missing_cells / total_cells if total_cells else 0.0
    affected = int(df.isna().any(axis=1).sum())
    rows = []
    for column in df.columns:
        count = int(df[column].isna().sum())
        ratio = count / len(df) if len(df) else 0.0
        rows.append({"字段": str(column), "缺失数量": count, "缺失率": f"{ratio:.2%}"})
    summary = pd.DataFrame(rows, columns=["字段", "缺失数量", "缺失率"])
    return {
        "dataset_missing_ratio": float(dataset_ratio),
        "affected_record_count": affected,
        "field_summary": summary,
    }


# ---------------------------------------------------------------- 格式化

def _candidate_keys(value):
    keys = [str(value).strip()]
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        keys.append(str(int(value)))
    return keys


def replace_enum_values(df, column, mapping):
    """根据映射表（原值 -> 新值）替换枚举值，未匹配的值保持不变。"""
    _ensure_column(df, column)
    if not mapping:
        raise ValueError("映射表为空，无法执行枚举值替换。")
    normalized = {str(k).strip(): v for k, v in mapping.items()}

    def convert(value):
        if pd.isna(value):
            return value
        for key in _candidate_keys(value):
            if key in normalized:
                return normalized[key]
        return value

    result = df.copy()
    result[column] = result[column].map(convert)
    return result


def format_numeric(df, column, decimal_places=2, percentage=False, scientific=False):
    """数值格式化：小数位数、百分比（数值视为小数比例）、科学计数法。

    未指定百分比或科学计数法时返回保留数值类型的四舍五入结果；
    否则返回格式化后的字符串。
    """
    _ensure_column(df, column)
    if decimal_places < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    numeric = _ensure_numeric(result[column], column)
    if not percentage and not scientific:
        result[column] = numeric.round(decimal_places)
        return result
    if percentage:
        numeric = numeric * 100

    def render(value):
        if pd.isna(value):
            return None
        if scientific:
            return f"{value:.{decimal_places}e}"
        return f"{value:.{decimal_places}f}%"

    result[column] = numeric.map(render)
    return result


def validate_date_format(date_format):
    """校验自定义日期格式是否合法，返回原格式字符串。"""
    if not date_format or not str(date_format).strip():
        raise ValueError("日期格式不能为空。")
    try:
        datetime(2024, 1, 2, 3, 4, 5).strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{date_format}") from exc
    return date_format


def _parse_dates(series):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(series, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(series, errors="coerce")


def standardize_dates(df, column, date_format="ISO"):
    """日期标准化：date_format 为 'ISO' 时输出 ISO 8601（YYYY-MM-DD），否则使用自定义 strftime 格式。

    无法解析的原始值保持不变。
    """
    _ensure_column(df, column)
    if str(date_format).strip().upper() in ("ISO", "ISO8601", "ISO 8601"):
        fmt = ISO_DATE_FORMAT
    else:
        fmt = validate_date_format(date_format)
    result = df.copy()
    series = result[column]
    parsed = _parse_dates(series)
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), series)
    return result


def _process_text(text, mode):
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        import re
        return re.sub(r"\s+", " ", text).strip()
    if mode == "no_space":
        import re
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        import re
        return re.sub(r"[^\w\s]", "", text)
    raise ValueError(f"不支持的字符串处理模式：{mode}")


def process_strings(df, column, mode):
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _ensure_column(df, column)
    mode = str(mode).strip().lower()
    if mode not in {key for key, _ in STRING_MODE_OPTIONS}:
        raise ValueError(f"不支持的字符串处理模式：{mode}")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else _process_text(str(v), mode)
    )
    return result


def apply_formatting_rule(df, rule, columns=None):
    """按格式化规则处理数据：数值字段格式化、日期字段标准化、分类字段映射与字符串处理。"""
    result = df.copy()
    targets = list(columns) if columns else list(result.columns)
    for column in targets:
        _ensure_column(result, column)
        field_type = detect_field_type(result[column])
        if field_type == TYPE_NUMERIC:
            result = format_numeric(
                result, column, rule.decimal_places, rule.percentage, rule.scientific_notation
            )
        elif field_type == TYPE_DATE:
            result = standardize_dates(result, column, rule.date_format)
        else:
            if rule.mapping and column == rule.mapping_column:
                result = replace_enum_values(result, column, rule.mapping)
            if rule.string_processing_mode not in ("", "none"):
                result = process_strings(result, column, rule.string_processing_mode)
    return result
