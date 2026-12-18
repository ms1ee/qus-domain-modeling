"""数据格式操作与数据清洗处理模块。"""
import datetime
import os
import re
import warnings
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from analysis import (
    get_numeric_series,
    iqr_bounds,
    outlier_mask,
    require_column,
    to_numeric_if_possible,
)
from excel_io import infer_data_type

MARK_CHARS = {"single": "'", "double": '"', "none": ""}
TRANSFORM_MODES = ("row_to_column", "column_to_row")
FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMBER_FORMATS = ("none", "decimal", "percent", "scientific")
OUTLIER_MODES = ("remove", "cap", "null")


def value_to_text(value):
    """将单元格值转换为文本；整数型浮点数去除小数部分。"""
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


@dataclass
class TransformationConfig:
    """行列转换配置。"""
    mode: str = "row_to_column"
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking: str = "none"
    include_key: bool = False

    def validate(self):
        if self.mode not in TRANSFORM_MODES:
            raise ValueError("转换模式无效")
        if self.text_marking not in MARK_CHARS:
            raise ValueError("文本标记方式无效，可选 single/double/none")
        if not self.delimiter:
            raise ValueError("分隔符不能为空")


@dataclass
class DataFormattingRule:
    """数据格式化规则（用于导出时批量应用）。"""
    decimal_places: int = 2
    number_format: str = "none"
    date_format: Optional[str] = None
    string_mode: Optional[str] = None
    mapping_path: Optional[str] = None
    mapping_column: Optional[str] = None

    def validate(self):
        if not isinstance(self.decimal_places, int) or self.decimal_places < 0:
            raise ValueError("小数位数必须为非负整数")
        if self.number_format not in NUMBER_FORMATS:
            raise ValueError("数值格式无效")
        if self.string_mode is not None and self.string_mode not in STRING_MODES:
            raise ValueError("字符串处理方式无效")
        if self.date_format:
            try:
                datetime.datetime(2000, 1, 1).strftime(self.date_format)
            except ValueError as exc:
                raise ValueError("日期格式无效") from exc


def _try_number(text):
    try:
        return float(text)
    except ValueError:
        return text


def handle_missing_values_fill(df, column, method):
    """对指定字段的缺失值进行填充，返回填充后的新 DataFrame。

    method 取值:
      "mean"   - 均值（仅数值型）
      "median" - 中位数（仅数值型）
      "mode"   - 众数
      "ffill"  - 前向填充
      "bfill"  - 后向填充
      其他字符串 - 作为常量填充（数值型字段自动转换为数字）
    """
    require_column(df, column)
    if not isinstance(method, str) or not method.strip():
        raise ValueError("填充方法不能为空")
    method = method.strip()
    result = df.copy()
    series = result[column]
    if method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method in ("mean", "median"):
        numeric = to_numeric_if_possible(series)
        if numeric is None:
            raise ValueError(f"字段 {column} 不是数值型，无法使用 {method} 填充")
        valid = numeric.dropna()
        if valid.empty:
            raise ValueError("字段没有有效值，无法计算统计量进行填充")
        fill_value = valid.mean() if method == "mean" else valid.median()
        result[column] = numeric.fillna(float(fill_value))
    elif method == "mode":
        valid = series.dropna()
        if valid.empty:
            raise ValueError("字段没有有效值，无法计算众数进行填充")
        result[column] = series.fillna(valid.mode().iloc[0])
    else:
        numeric = to_numeric_if_possible(series)
        value = _try_number(method) if numeric is not None else method
        result[column] = series.fillna(value)
    return result


def drop_missing(df, columns=None):
    """删除含缺失值的记录。columns 为空时检查所有字段。"""
    if columns:
        for col in columns:
            require_column(df, col)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def missing_value_statistics(df):
    """缺失值统计：字段维度与记录维度。"""
    total_rows = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append({
            "字段": str(col),
            "缺失数": missing,
            "缺失比例": (missing / total_rows) if total_rows else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段", "缺失数", "缺失比例"])

    missing_per_row = df.isna().sum(axis=1).values
    rows_with_missing = int((missing_per_row > 0).sum())
    detail = pd.DataFrame({
        "记录序号": df.index.values,
        "缺失字段数": missing_per_row,
        "缺失比例": missing_per_row / len(df.columns) if len(df.columns) else 0.0,
    })
    detail = detail[detail["缺失字段数"] > 0].reset_index(drop=True)
    return {
        "field": field_df,
        "record_summary": {
            "totalRecords": total_rows,
            "recordsWithMissing": rows_with_missing,
            "recordMissingRatio": (rows_with_missing / total_rows) if total_rows else 0.0,
        },
        "record_detail": detail,
    }


def _format_element(value, prefix, suffix, marking="none"):
    quote = MARK_CHARS[marking]
    return f"{prefix}{quote}{value}{quote}{suffix}"


def row_to_column(df, key_column, value_columns, config):
    """行转列：按键字段聚合，每个值字段的元素用分隔符合并到一个单元格中。"""
    config.validate()
    require_column(df, key_column)
    if not value_columns:
        raise ValueError("请至少选择一个值字段")
    for col in value_columns:
        require_column(df, col)
    if key_column in value_columns:
        raise ValueError("键字段不能同时作为值字段")
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        row = {key_column: key}
        for col in value_columns:
            items = [
                _format_element(value_to_text(v), config.prefix, config.suffix)
                for v in group[col] if not pd.isna(v)
            ]
            text = config.delimiter.join(items)
            if config.include_key:
                text = f"{key}{config.connector}{text}"
            row[col] = text
        rows.append(row)
    return pd.DataFrame(rows, columns=[key_column] + list(value_columns))


def column_to_row(df, columns, config):
    """列转行（逐行模式）：每一行的所选字段合并为一条文本，支持文本标记。"""
    config.validate()
    if not columns:
        raise ValueError("请至少选择一个字段")
    for col in columns:
        require_column(df, col)
    results = []
    for _, row in df[columns].iterrows():
        pieces = []
        for col in columns:
            value = row[col]
            if pd.isna(value):
                continue
            text = _format_element(value_to_text(value), config.prefix, config.suffix, config.text_marking)
            if config.include_key:
                text = f"{col}{config.connector}{text}"
            pieces.append(text)
        results.append(config.delimiter.join(pieces))
    return pd.DataFrame({"行合并结果": results})


def load_mapping_file(path):
    """读取映射表（第一列为原值，第二列为替换值），返回字典。"""
    if not path or not os.path.isfile(path):
        raise ValueError("映射表文件不存在")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    elif ext == ".csv":
        table = pd.read_csv(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .xlsx/.xls/.csv 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、替换值）")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表没有有效条目")
    return mapping


def apply_mapping(df, column, mapping):
    """枚举值替换：未在映射表中出现的值保持原样。"""
    require_column(df, column)
    if not mapping:
        raise ValueError("映射表为空")
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(value_to_text(value).strip(), value)

    result[column] = df[column].map(_map)
    return result


def format_numeric(df, column, decimal_places=2, number_format="decimal"):
    """数值格式化：普通小数、百分比、科学计数法。"""
    if number_format not in NUMBER_FORMATS or number_format == "none":
        raise ValueError("数值格式无效，可选 decimal/percent/scientific")
    if not isinstance(decimal_places, int) or decimal_places < 0:
        raise ValueError("小数位数必须为非负整数")
    numeric = get_numeric_series(df, column)
    result = df.copy()
    if number_format == "decimal":
        result[column] = numeric.round(decimal_places)
    elif number_format == "percent":
        result[column] = numeric.map(
            lambda x: f"{x * 100:.{decimal_places}f}%" if pd.notna(x) else None)
    else:
        result[column] = numeric.map(
            lambda x: f"{x:.{decimal_places}e}" if pd.notna(x) else None)
    return result


def format_dates(df, column, date_format):
    """日期标准化：解析为日期后按指定格式输出。"""
    require_column(df, column)
    if not date_format:
        raise ValueError("日期格式不能为空")
    try:
        datetime.datetime(2000, 1, 1).strftime(date_format)
    except ValueError as exc:
        raise ValueError("日期格式无效") from exc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    if parsed.isna().all() and df[column].notna().any():
        raise ValueError(f"字段 {column} 无法解析为日期")
    result = df.copy()
    result[column] = parsed.dt.strftime(date_format)
    return result


def _remove_special(text):
    return re.sub(r"[^\w\s]", "", text)


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去除首尾空格、去除所有空格、过滤特殊字符。"""
    require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效")
    funcs = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "strip": str.strip,
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": _remove_special,
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def mark_outliers(df, column, flag_column=None):
    """异常值标记：新增布尔列标识异常记录。"""
    mask = outlier_mask(df, column)
    result = df.copy()
    result[flag_column or f"{column}_异常标记"] = mask.values
    return result


def handle_outliers(df, column, mode):
    """异常值处理。mode: remove（删除）、cap（截断为IQR边界）、null（替换为空值）。"""
    if mode not in OUTLIER_MODES:
        raise ValueError("异常值处理方式无效，可选 remove/cap/null")
    mask = outlier_mask(df, column)
    if mode == "remove":
        return df[~mask.values].reset_index(drop=True)
    numeric = get_numeric_series(df, column)
    _, _, lower, upper = iqr_bounds(df, column)
    result = df.copy()
    if mode == "cap":
        result[column] = numeric.clip(lower=lower, upper=upper)
    else:
        result[column] = numeric.mask(mask)
    return result


def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化，返回 (新DataFrame, {"mean":..., "standardDeviation":...})。"""
    numeric = get_numeric_series(df, column)
    valid = numeric.dropna()
    if len(valid) < 2:
        raise ValueError("有效数值不足，无法进行Z-score标准化")
    mean = float(valid.mean())
    std = float(valid.std(ddof=1))
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为0，无法进行Z-score标准化")
    result = df.copy()
    name = new_column or f"{column}_zscore"
    result[name] = (numeric - mean) / std
    return result, {"mean": mean, "standardDeviation": std}


def apply_formatting_rule(df, rule):
    """按格式化规则批量处理数据（数值、日期、字符串、映射）。"""
    rule.validate()
    kinds = {col: infer_data_type(df[col]) for col in df.columns}
    result = df.copy()
    for col in df.columns:
        kind = kinds[col]
        if kind == "numerical" and rule.number_format != "none":
            result = format_numeric(result, col, rule.decimal_places, rule.number_format)
        elif kind == "date" and rule.date_format:
            result = format_dates(result, col, rule.date_format)
        elif kind == "categorical" and rule.string_mode:
            result = process_strings(result, col, rule.string_mode)
    if rule.mapping_path and rule.mapping_column:
        mapping = load_mapping_file(rule.mapping_path)
        result = apply_mapping(result, rule.mapping_column, mapping)
    return result
