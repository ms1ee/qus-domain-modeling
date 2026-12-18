"""数据格式操作与数据内容清洗模块。"""

import re
import warnings

import numpy as np
import pandas as pd
from pandas.api.types import is_numeric_dtype

try:
    from src.analysis import (
        iqr_bounds,
        iqr_outlier_mask,
        is_numeric_column,
        require_column,
        require_numeric_column,
        zscore_outlier_mask,
        zscore_stats,
        zscore_values,
    )
except ImportError:
    from analysis import (
        iqr_bounds,
        iqr_outlier_mask,
        is_numeric_column,
        require_column,
        require_numeric_column,
        zscore_outlier_mask,
        zscore_stats,
        zscore_values,
    )

MARKING_QUOTES = {"none": "", "single": "'", "double": '"'}
NUMERIC_MODES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
FILL_METHODS = ("mean", "median", "mode")


def to_text(value):
    """将单元格值转换为文本；整数值的浮点数去掉小数部分。"""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ---------------------------------------------------------------- 行列转换

def transform_row_to_column(df, key_column, value_column, delimiter=",",
                            connector="", prefix="", suffix=""):
    """行转列：按聚合键分组，将值列合并为一个单元格。

    每个值先加上 prefix / suffix，值之间使用 delimiter + connector 连接。
    """
    require_column(df, key_column)
    require_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if delimiter is None or delimiter == "":
        raise ValueError("分隔符不能为空。")
    separator = delimiter + (connector or "")
    work = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    groups = {}
    order = []
    for key, value in zip(work[key_column], work[value_column]):
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(f"{prefix}{to_text(value)}{suffix}")
    return pd.DataFrame({
        key_column: order,
        value_column: [separator.join(groups[k]) for k in order],
    })


def transform_column_to_row(df, value_column, prefix="", suffix="", marking="none"):
    """列转行（逐行模式）：固定以逗号拆分单元格内容，每个值占一行。

    marking 可选 none / single（单引号）/ double（双引号）。
    """
    require_column(df, value_column)
    if marking not in MARKING_QUOTES:
        raise ValueError("文本标记方式无效。")
    quote = MARKING_QUOTES[marking]
    pieces = []
    for value in df[value_column].dropna():
        for part in to_text(value).split(","):
            part = part.strip()
            if part:
                pieces.append(f"{quote}{prefix}{part}{suffix}{quote}")
    return pd.DataFrame({value_column: pieces})


# ---------------------------------------------------------------- 数据格式化

def parse_mapping_text(text):
    """解析 '键=值' 形式的映射文本，多组之间使用逗号或分号分隔。"""
    parts = [p for p in re.split(r"[;,；，]", text or "") if p.strip()]
    if not parts:
        raise ValueError("映射内容不能为空。")
    mapping = {}
    for part in parts:
        if "=" not in part:
            raise ValueError(f"映射格式错误：'{part.strip()}'，应为 键=值 形式。")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射格式错误：'{part.strip()}'，键不能为空。")
        mapping[key] = value.strip()
    return mapping


def replace_enum_values(df, column, mapping):
    """枚举值替换：根据 mapping 将字段中的旧值替换为新值。"""
    require_column(df, column)
    str_mapping = {str(k): v for k, v in mapping.items()}
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return str_mapping.get(to_text(value), value)

    result[column] = result[column].map(_replace)
    return result


def format_numeric(df, column, decimals=2, mode="fixed"):
    """数值格式化：fixed 定点小数、percent 百分比、scientific 科学计数法。"""
    values = require_numeric_column(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式无效，请选择 fixed、percent 或 scientific。")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为不小于 0 的整数。")
    result = df.copy()
    if mode == "fixed":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def standardize_dates(df, column, precision="date"):
    """日期标准化为 ISO 8601：date=YYYY-MM-DD，datetime=YYYY-MM-DDTHH:MM:SS。
    无法解析的值保持原样。"""
    require_column(df, column)
    if precision not in DATE_FORMATS:
        raise ValueError("日期格式无效，请选择 date 或 datetime。")
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(DATE_FORMATS[precision])
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, column, mode):
    """字符串处理：upper/lower/title 大小写转换，strip 去首尾空格，
    remove_spaces 去除所有空白，filter_special 过滤特殊字符。"""
    require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")

    def _apply(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    result = df.copy()
    result[column] = df[column].map(_apply)
    return result


def apply_format_config(df, config):
    """按格式化配置批量应用规则。
    config 结构：{"enum": {字段: {原值: 新值}}, "string": {字段: 模式},
                  "date": {字段: 精度}, "numeric": {字段: {"decimals": int, "mode": str}}}
    """
    result = df.copy()
    if not config:
        return result
    for column, mapping in config.get("enum", {}).items():
        if column in result.columns:
            result = replace_enum_values(result, column, mapping)
    for column, mode in config.get("string", {}).items():
        if column in result.columns:
            result = process_strings(result, column, mode)
    for column, precision in config.get("date", {}).items():
        if column in result.columns:
            result = standardize_dates(result, column, precision)
    for column, options in config.get("numeric", {}).items():
        if column in result.columns and is_numeric_dtype(result[column]):
            result = format_numeric(result, column, options["decimals"], options["mode"])
    return result


# ---------------------------------------------------------------- 缺失值处理

def missing_record_stats(df):
    """按记录维度统计缺失情况（不提供字段维度的缺失统计）。"""
    total = int(len(df))
    missing_per_row = df.isna().sum(axis=1)
    rows_with_missing = int((missing_per_row > 0).sum())
    distribution = {
        int(k): int(v) for k, v in missing_per_row.value_counts().sort_index().items()
    }
    return {
        "总记录数": total,
        "完整记录数": total - rows_with_missing,
        "含缺失值记录数": rows_with_missing,
        "含缺失值记录比例": (rows_with_missing / total) if total else 0.0,
        "各记录缺失字段数分布": distribution,
    }


def drop_missing_rows(df, subset=None):
    """删除包含缺失值的记录（可指定字段子集）。"""
    return df.dropna(subset=subset).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """对数值字段的缺失值进行填充。

    method 可选：'mean'（均值）、'median'（中位数）、'mode'（众数），
    或任意可转换为数值的字符串（作为自定义填充值）。
    """
    require_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError("缺失值填充仅适用于数值型字段。")
    series = pd.to_numeric(df[column], errors="coerce").astype(float)
    method_text = str(method).strip().lower()
    if method_text == "mean":
        value = series.mean()
    elif method_text == "median":
        value = series.median()
    elif method_text == "mode":
        modes = series.mode()
        if modes.empty:
            raise ValueError("该字段没有有效数值，无法计算众数。")
        value = modes.iloc[0]
    else:
        try:
            value = float(str(method).strip())
        except ValueError:
            raise ValueError("填充方法无效，请使用 mean、median、mode 或自定义数值。")
    if pd.isna(value):
        raise ValueError("该字段没有有效数值，无法计算填充值。")
    result = df.copy()
    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------- 异常值处理

def zscore_transform(df, column, threshold):
    """Z-score 标准化转换：新增 'Z分数' 列与按阈值判定的 'Z异常标记' 列。"""
    values = require_numeric_column(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须大于 0。")
    z = zscore_values(values)
    result = df.copy()
    result[f"{column}_Z分数"] = z
    result[f"{column}_Z异常标记"] = z.abs() > threshold
    return result


def handle_outliers(df, column, method="iqr", action="mark", threshold=3.0,
                    strategy="bounds"):
    """异常值处理。

    method: 'iqr' 或 'zscore'
    action: 'mark'（新增异常标记列）或 'replace'（替换异常值）
    strategy（replace 时）: 'bounds' 截断至边界，'median' 替换为中位数，'nan' 替换为空值
    """
    values = require_numeric_column(df, column)
    if values.dropna().empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if method == "iqr":
        lower, upper = iqr_bounds(values)
        mask = iqr_outlier_mask(values)
    elif method == "zscore":
        if threshold is None or threshold <= 0:
            raise ValueError("Z-score阈值必须大于 0。")
        mean, std = zscore_stats(values)
        if not std > 0:
            raise ValueError("字段标准差为 0 或无效，无法进行 Z-score 异常处理。")
        lower = mean - threshold * std
        upper = mean + threshold * std
        mask = zscore_outlier_mask(values, threshold)
    else:
        raise ValueError("异常检测方法无效，请选择 iqr 或 zscore。")

    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
        return result
    if action != "replace":
        raise ValueError("异常处理方式无效，请选择 mark 或 replace。")
    if strategy == "bounds":
        result[column] = values.clip(lower, upper)
    elif strategy == "median":
        median = values[~mask].median()
        result[column] = values.mask(mask, median)
    elif strategy == "nan":
        result[column] = values.mask(mask, np.nan)
    else:
        raise ValueError("替换策略无效，请选择 bounds、median 或 nan。")
    return result
