"""数据处理模块：缺失值处理、异常值处理、标准化、枚举替换、格式化及行列转换。"""

import math
import re
import warnings
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

try:
    from .analysis import (
        DATE,
        NUMERICAL,
        TEXT,
        compute_iqr_bounds,
        ensure_numerical_column,
        infer_data_type,
        to_numeric_series,
    )
except ImportError:
    from analysis import (
        DATE,
        NUMERICAL,
        TEXT,
        compute_iqr_bounds,
        ensure_numerical_column,
        infer_data_type,
        to_numeric_series,
    )

OUTLIER_FLAG_SUFFIX = "_异常标记"
ZSCORE_SUFFIX = "_zscore"
ZSCORE_FLAG_SUFFIX = "_zscore异常"
MISSING_FILL_METHODS = ("mean", "median", "mode")
OUTLIER_REPLACE_MODES = ("nan", "clip", "median")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "filter_special")
TEXT_MARKS = {"single": "'", "double": '"', "none": ""}
COLUMN_TO_ROW_DELIMITER = ","


@dataclass
class FormattingRule:
    """格式化规则配置，用于导出时统一应用。"""
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "date"
    string_mode: Optional[str] = None
    mappings: dict = field(default_factory=dict)


# ---------------------------------------------------------------- 缺失值处理

def missing_statistics(df):
    """按记录维度统计缺失情况。"""
    total = len(df)
    missing_rows = int(df.isna().any(axis=1).sum())
    return {
        "total_rows": total,
        "missing_rows": missing_rows,
        "missing_row_ratio": (missing_rows / total) if total else 0.0,
    }


def delete_missing_rows(df, columns=None):
    """删除包含缺失值的记录（可指定字段范围）。"""
    if columns is not None:
        for col in columns:
            if col not in df.columns:
                raise KeyError(f"字段不存在：{col}")
    return df.dropna(subset=columns).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """对数值字段进行缺失值填充。

    method 可为 "mean"（均值）、"median"（中位数）、"mode"（众数），
    或一个数值字符串表示自定义填充值。
    """
    ensure_numerical_column(df, column)
    numeric = to_numeric_series(df[column])
    key = str(method).strip().lower()
    if key == "mean":
        value = numeric.mean()
    elif key == "median":
        value = numeric.median()
    elif key == "mode":
        modes = numeric.mode()
        value = modes.iloc[0] if not modes.empty else float("nan")
    else:
        try:
            value = float(str(method).strip())
        except ValueError as exc:
            raise ValueError("填充方式必须为 mean、median、mode 或自定义数值") from exc
    if pd.isna(value) or not math.isfinite(float(value)):
        raise ValueError(f"字段“{column}”没有有效数据，无法计算填充值")
    result = df.copy()
    result[column] = numeric.fillna(value)
    return result


# ---------------------------------------------------------------- 异常值处理

def mark_outliers_iqr(df, column):
    """使用IQR标记异常值，新增布尔标记列。"""
    ensure_numerical_column(df, column)
    _, _, lower, upper = compute_iqr_bounds(df, column)
    numeric = to_numeric_series(df[column])
    flag = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    result = df.copy()
    result[column + OUTLIER_FLAG_SUFFIX] = flag
    return result


def replace_outliers_iqr(df, column, mode="nan"):
    """使用IQR识别异常值并处理：nan（替换为缺失值）、clip（截断到边界）、median（替换为中位数）。"""
    if mode not in OUTLIER_REPLACE_MODES:
        raise ValueError("异常值处理方式必须为 nan、clip 或 median")
    ensure_numerical_column(df, column)
    _, _, lower, upper = compute_iqr_bounds(df, column)
    numeric = to_numeric_series(df[column])
    outlier_mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    result = df.copy()
    if mode == "nan":
        result[column] = numeric.mask(outlier_mask)
    elif mode == "clip":
        result[column] = numeric.clip(lower=lower, upper=upper)
    else:
        result[column] = numeric.mask(outlier_mask, numeric.median())
    return result


def zscore_normalize(df, column, threshold):
    """Z-score标准化：新增标准化列，并依据阈值标记超出范围的值。"""
    ensure_numerical_column(df, column)
    if not isinstance(threshold, (int, float)) or threshold <= 0:
        raise ValueError("Z-score阈值必须为大于0的数值")
    numeric = to_numeric_series(df[column])
    mean = numeric.mean()
    std = numeric.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为0或有效数据不足，无法进行Z-score标准化")
    z_values = (numeric - mean) / std
    result = df.copy()
    result[column + ZSCORE_SUFFIX] = z_values
    result[column + ZSCORE_FLAG_SUFFIX] = (z_values.abs() > threshold).fillna(False).astype(bool)
    return result


# ---------------------------------------------------------------- 枚举值替换

def parse_mapping_text(text):
    """解析 key=value 形式的映射文本，多组之间可用逗号或分号分隔。"""
    mapping = {}
    for part in re.split(r"[;；,，\n]", str(text)):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误：“{part}”，应为 原值=新值")
        source, target = part.split("=", 1)
        source = source.strip()
        if not source:
            raise ValueError(f"映射格式错误：“{part}”，原值不能为空")
        mapping[source] = target.strip()
    if not mapping:
        raise ValueError("映射规则不能为空")
    return mapping


def apply_value_mapping(df, column, mapping):
    """按映射表替换字段中的枚举值。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = df.copy()
    result[column] = result[column].apply(
        lambda value: mapping.get(str(value), value) if pd.notna(value) else value
    )
    return result


# ---------------------------------------------------------------- 格式化

def format_numeric(df, column, decimal_places=2, number_format="decimal"):
    """数值格式化：小数位保留、百分比、科学计数法。"""
    ensure_numerical_column(df, column)
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式必须为 decimal、percent 或 scientific")
    result = df.copy()
    numeric = to_numeric_series(result[column])
    if number_format == "decimal":
        result[column] = numeric.round(decimal_places)
    elif number_format == "percent":
        result[column] = numeric.map(
            lambda x: None if pd.isna(x) else f"{x * 100:.{decimal_places}f}%"
        )
    else:
        result[column] = numeric.map(
            lambda x: None if pd.isna(x) else f"{x:.{decimal_places}e}"
        )
    return result


def standardize_dates(df, column, date_format="date"):
    """日期标准化，仅输出 ISO 8601 格式（date: YYYY-MM-DD；datetime: YYYY-MM-DDTHH:MM:SS）。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if date_format not in DATE_FORMATS:
        raise ValueError("日期格式必须为 date 或 datetime")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(DATE_FORMATS[date_format])
    result[column] = formatted.where(parsed.notna(), None)
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效")

    def convert(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fa5\s]", "", text)

    result = df.copy()
    result[column] = result[column].apply(convert)
    return result


def apply_formatting_rule(df, rule):
    """按格式化规则处理整个数据表：数值格式化、日期标准化、枚举映射与字符串处理。"""
    result = df.copy()
    for col in list(result.columns):
        data_type = infer_data_type(result[col])
        if data_type == NUMERICAL:
            result = format_numeric(result, col, rule.decimal_places, rule.number_format)
        elif data_type == DATE:
            result = standardize_dates(result, col, rule.date_format)
        elif data_type == TEXT:
            if rule.mappings:
                result = apply_value_mapping(result, col, rule.mappings)
            if rule.string_mode:
                result = process_strings(result, col, rule.string_mode)
    return result


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """行转列：按聚合键分组，将值字段的各行合并为一个单元格。

    单元格内各项之间的分隔符为 delimiter + connector，每项前后可加 prefix / suffix。
    """
    for col in (key_column, value_column):
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    separator = f"{delimiter}{connector}"
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{value}{suffix}" for value in group[value_column] if pd.notna(value)]
        rows.append({key_column: key, value_column: separator.join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df, value_columns, connector="", prefix="", suffix="", text_mark="none"):
    """列转行（逐行模式）：每行的所选字段值按逗号连接为一个字符串。

    分隔符始终为逗号，可附加连接符、前缀、后缀及文本标记（single/double/none）。
    """
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记必须为 single、double 或 none")
    for col in value_columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    mark = TEXT_MARKS[text_mark]
    separator = f"{COLUMN_TO_ROW_DELIMITER}{connector}"
    texts = []
    for _, row in df[value_columns].iterrows():
        items = [f"{prefix}{mark}{value}{mark}{suffix}" for value in row if pd.notna(value)]
        texts.append(separator.join(items))
    return pd.DataFrame({"行号": range(1, len(texts) + 1), "行文本": texts})
