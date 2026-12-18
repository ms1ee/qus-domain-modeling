"""数据格式操作与数据清洗：行列转换、格式化、缺失值与异常值处理、Z-score 标准化。"""
import re
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd

from analysis import iqr_bounds
from data_io import DATE_TYPE, NUMERIC_TYPE, classify_series

QUOTE_MARKS = {"single": "'", "double": '"', "none": ""}
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
OUTLIER_ACTIONS = ("mark", "clip", "nan", "median")


@dataclass
class TransformationConfig:
    """行列转换配置。"""
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"


@dataclass
class FormattingRule:
    """数据格式化规则。"""
    decimal_places: int | None = None
    number_format: str = "none"          # none / percent / scientific
    date_format: str | None = None       # strftime 格式
    string_processing_mode: str = "none"  # none/upper/lower/title/strip_spaces/filter_special
    mapping: dict | None = None          # 枚举值映射表


def _ensure_columns(df, columns):
    missing = [str(column) for column in columns if column not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(missing)}")


def _to_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _label(name, connector, value):
    """字段名 + 连接符 + 值；连接符为空时仅返回值。"""
    return f"{name}{connector}{value}" if connector else value


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, aggregation_key, value_columns, config):
    """行转列：按聚合键分组，将各值字段的多行值合并为一个单元格。"""
    value_columns = list(value_columns)
    if not value_columns:
        raise ValueError("请至少选择一个值字段")
    _ensure_columns(df, [aggregation_key, *value_columns])
    result = []
    for key, group in df.groupby(aggregation_key, sort=False, dropna=False):
        row = {aggregation_key: key}
        for column in value_columns:
            items = []
            for value in group[column]:
                if pd.isna(value):
                    continue
                items.append(config.prefix
                             + _label(column, config.connector, _to_text(value))
                             + config.suffix)
            row[column] = config.delimiter.join(items)
        result.append(row)
    return pd.DataFrame(result, columns=[aggregation_key, *value_columns])


def column_to_row(df, value_columns, config, output_column="行合并结果"):
    """按行转换：每一行的指定字段合并为一条文本，支持文本标记（单引号/双引号/无）。"""
    value_columns = list(value_columns)
    if not value_columns:
        raise ValueError("请至少选择一个字段")
    _ensure_columns(df, value_columns)
    quote = QUOTE_MARKS.get(config.text_marking_mode)
    if quote is None:
        raise ValueError(f"不支持的文本标记方式：{config.text_marking_mode}")
    rows = []
    for _, record in df[value_columns].iterrows():
        items = []
        for column in value_columns:
            value = record[column]
            if pd.isna(value):
                continue
            marked = f"{quote}{_to_text(value)}{quote}"
            items.append(config.prefix + _label(column, config.connector, marked) + config.suffix)
        rows.append(config.delimiter.join(items))
    return pd.DataFrame({output_column: rows})


# ---------------------------------------------------------------- 数据格式化

def apply_mapping(series, mapping):
    """按映射表替换枚举值。"""
    return series.map(lambda v: v if pd.isna(v) else mapping.get(_to_text(v), v))


def format_number_series(series, rule):
    """数值格式化：保留小数位、百分比或科学计数法。"""
    places = rule.decimal_places
    if rule.number_format == "percent":
        places = 2 if places is None else places
        return series.map(lambda v: v if pd.isna(v) else f"{v * 100:.{places}f}%")
    if rule.number_format == "scientific":
        places = 2 if places is None else places
        return series.map(lambda v: v if pd.isna(v) else f"{v:.{places}e}")
    if places is None:
        return series
    return series.round(places)


def format_date_series(series, date_format):
    """日期标准化为指定格式。"""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    return parsed.dt.strftime(date_format)


def process_string_series(series, mode):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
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
        if mode == "strip_spaces":
            return re.sub(r"\s+", "", text)
        if mode == "filter_special":
            return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)
        return text
    return series.map(convert)


def apply_formatting(df, rule, columns=None):
    """按格式化规则处理指定字段（默认全部字段），返回新的 DataFrame。"""
    result = df.copy()
    targets = list(columns) if columns else list(result.columns)
    _ensure_columns(result, targets)
    for column in targets:
        original = result[column]
        data_type = classify_series(original)
        series = apply_mapping(original, rule.mapping) if rule.mapping else original
        if rule.date_format and data_type == DATE_TYPE:
            series = format_date_series(series, rule.date_format)
        elif pd.api.types.is_numeric_dtype(series):
            series = format_number_series(series, rule)
        if (rule.string_processing_mode not in (None, "none")
                and not pd.api.types.is_numeric_dtype(series)
                and not pd.api.types.is_datetime64_any_dtype(series)):
            series = process_string_series(series, rule.string_processing_mode)
        result[column] = series
    return result


# ---------------------------------------------------------------- 缺失值处理

def missing_statistics(df):
    """缺失值统计：按字段与按记录两个维度。"""
    total_rows = len(df)
    total_columns = max(len(df.columns), 1)
    fields = pd.DataFrame({
        "字段名": [str(column) for column in df.columns],
        "缺失数量": [int(df[column].isna().sum()) for column in df.columns],
    })
    fields["缺失比例"] = (fields["缺失数量"] / total_rows).round(4) if total_rows else 0.0

    per_row = df.isna().sum(axis=1).to_numpy()
    mask = per_row > 0
    positions = np.where(mask)[0]
    records = pd.DataFrame({
        "行号": positions + 1,
        "缺失字段数": per_row[mask],
        "缺失比例": np.round(per_row[mask] / total_columns, 4),
    }, columns=["行号", "缺失字段数", "缺失比例"])
    return {
        "fields": fields,
        "records": records,
        "total_records": total_rows,
        "incomplete_records": int(mask.sum()),
    }


def drop_missing_rows(df, columns=None):
    """删除指定字段（默认全部字段）中含缺失值的记录。"""
    if columns:
        _ensure_columns(df, columns)
    return df.dropna(subset=list(columns) if columns else None).copy()


def handle_missing_values_fill(df, column, method):
    """按指定方法填充字段缺失值，返回填充后的 DataFrame。
    method: mean / median / mode / zero / ffill / bfill
    """
    _ensure_columns(df, [column])
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    result = df.copy()
    series = result[column]
    if not series.isna().any():
        return result
    if method in ("mean", "median") and not pd.api.types.is_numeric_dtype(series):
        raise ValueError("均值与中位数填充仅适用于数值字段")
    if method == "ffill":
        result[column] = series.ffill()
        return result
    if method == "bfill":
        result[column] = series.bfill()
        return result
    if method == "mean":
        value = series.mean()
    elif method == "median":
        value = series.median()
    elif method == "mode":
        modes = series.mode()
        if modes.empty:
            raise ValueError("该字段没有可用的众数")
        value = modes.iloc[0]
    else:
        value = 0
    if pd.isna(value):
        raise ValueError("该字段没有有效数据，无法计算填充值")
    result[column] = series.fillna(value)
    return result


def fill_missing_constant(df, column, value):
    """使用自定义常量填充字段缺失值。"""
    _ensure_columns(df, [column])
    result = df.copy()
    if pd.api.types.is_numeric_dtype(result[column]):
        try:
            value = float(value)
        except ValueError as exc:
            raise ValueError("数值字段的填充常量必须为数字") from exc
    result[column] = result[column].fillna(value)
    return result


# ---------------------------------------------------------------- 异常值处理与标准化

def handle_outliers(df, column, action, lower, upper):
    """对异常值进行处理。action: mark（标记）/ clip（边界值）/ nan（空值）/ median（中位数）。"""
    _ensure_columns(df, [column])
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError("异常值处理仅适用于数值字段")
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    series = df[column].astype(float)
    mask = (series < lower) | (series > upper)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "clip":
        result[column] = series.clip(lower, upper)
    elif action == "nan":
        result.loc[mask, column] = np.nan
    else:
        normal_median = series[~mask].median()
        if pd.isna(normal_median):
            raise ValueError("没有正常值可用于计算中位数")
        result.loc[mask, column] = normal_median
    return result


def zscore_normalize(df, column):
    """Z-score 标准化，新增 "<字段>_Z分数" 列。返回 (新DataFrame, 均值, 标准差)。"""
    _ensure_columns(df, [column])
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError("Z-score 标准化仅适用于数值字段")
    series = df[column].astype(float)
    mean = float(series.mean())
    std = float(series.std())
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为 0 或无有效数据，无法进行 Z-score 标准化")
    result = df.copy()
    result[f"{column}_Z分数"] = (series - mean) / std
    return result, mean, std
