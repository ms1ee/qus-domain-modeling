"""数据格式处理、缺失值处理与格式化规则模块。"""
import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd
from pandas.api import types as ptypes

from src.excel_io import detect_field_type

NUMBER_FORMATS = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
ISO_DATE_FORMAT = "%Y-%m-%d"


@dataclass
class FormattingRule:
    """格式化规则配置。"""
    decimal_places: int = 2
    number_format: str = "fixed"
    date_format: str = "ISO"
    string_processing_mode: str = "none"
    mapping_path: Optional[str] = None
    mapping: Optional[dict] = None
    mapping_columns: list = field(default_factory=list)


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段缺失值，返回填充后的新 DataFrame。

    method 可取：mean（均值）、median（中位数）、mode（众数）、
    ffill（前向填充）、bfill（后向填充）、zero（填充0）、constant:<值>（常数）。
    """
    _require_column(df, column)
    if not isinstance(method, str) or not method.strip():
        raise ValueError("填充方法不能为空")
    method_text = method.strip()
    key = method_text.lower()
    result = df.copy()
    series = result[column]
    numeric = ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)

    if key.startswith("constant:"):
        raw = method_text.split(":", 1)[1]
        if numeric:
            try:
                value = float(raw)
            except ValueError:
                raise ValueError("数值字段的常数填充值必须是数字")
        else:
            value = raw
        result[column] = series.fillna(value)
    elif key in ("mean", "median"):
        if not numeric:
            raise ValueError("均值/中位数填充仅适用于数值字段")
        fill = series.mean() if key == "mean" else series.median()
        if pd.isna(fill):
            raise ValueError("该字段没有有效数值，无法计算填充值")
        result[column] = series.fillna(fill)
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效众数，无法填充")
        result[column] = series.fillna(modes.iloc[0])
    elif key == "ffill":
        result[column] = series.ffill()
    elif key == "bfill":
        result[column] = series.bfill()
    elif key == "zero":
        if not numeric:
            raise ValueError("填充0仅适用于数值字段")
        result[column] = series.fillna(0)
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    return result


def missing_statistics(df):
    """缺失值统计：返回 (按字段统计表, 按记录统计字典)。"""
    total = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append({
            "字段名": str(col),
            "缺失数量": missing,
            "缺失率": (missing / total) if total else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数量", "缺失率"])
    rows_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    record_stats = {
        "总记录数": total,
        "含缺失记录数": rows_with_missing,
        "完整记录数": total - rows_with_missing,
        "含缺失记录比例": (rows_with_missing / total) if total else 0.0,
    }
    return field_df, record_stats


def delete_missing_rows(df, columns=None):
    """删除含缺失值的记录。columns 为 None 时对所有字段判断。"""
    if columns is not None:
        for col in columns:
            _require_column(df, col)
    return df.dropna(subset=columns).reset_index(drop=True)


# ---------------------------------------------------------------- 格式化

def load_mapping_file(path):
    """读取枚举值映射表：首行为表头，第1列为原值，第2列为新值。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path)
    elif ext == ".csv":
        table = pd.read_csv(path, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 xlsx/xls/csv 格式")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）")
    mapping = {}
    for _, row in table.iloc[:, :2].iterrows():
        if pd.isna(row.iloc[0]):
            continue
        new_value = "" if pd.isna(row.iloc[1]) else str(row.iloc[1]).strip()
        mapping[str(row.iloc[0]).strip()] = new_value
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录")
    return mapping


def apply_mapping(df, column, mapping):
    """按映射表替换枚举值，返回 (新 DataFrame, 未匹配记录数)。"""
    _require_column(df, column)
    result = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    unmapped = sum(1 for v in df[column].dropna() if str(v).strip() not in mapping)
    result[column] = result[column].map(convert)
    return result, int(unmapped)


def format_numeric(df, columns, decimals=2, number_format="fixed"):
    """数值格式化：固定小数位 / 百分比 / 科学计数法。"""
    if decimals < 0:
        raise ValueError("小数位数不能为负数")
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{number_format}")
    result = df.copy()
    for col in columns:
        _require_column(result, col)
        if not ptypes.is_numeric_dtype(result[col]):
            raise ValueError(f"字段 {col} 不是数值型，无法格式化")
        series = result[col]
        if number_format == "fixed":
            result[col] = series.round(decimals)
        elif number_format == "percent":
            result[col] = series.map(
                lambda v: "" if pd.isna(v) else f"{v * 100:.{decimals}f}%")
        else:
            result[col] = series.map(
                lambda v: "" if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, column, date_format="ISO"):
    """日期标准化：ISO 8601（YYYY-MM-DD）或自定义 strftime 格式。无法解析的值保持原样。"""
    _require_column(df, column)
    fmt = ISO_DATE_FORMAT if str(date_format).strip().upper() in ("ISO", "ISO8601", "ISO 8601") \
        else str(date_format)
    try:
        pd.Timestamp(2000, 1, 1).strftime(fmt)
    except ValueError:
        raise ValueError(f"无效的日期格式：{fmt}")
    result = df.copy()
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")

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
        if mode == "trim":
            return re.sub(r"\s+", " ", text).strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text).strip()  # filter_special

    result = df.copy()
    result[column] = result[column].map(convert)
    return result


def apply_formatting_rule(df, rule):
    """按格式化规则处理整张表：数值格式化、日期标准化、字符串处理、映射替换。"""
    result = df.copy()
    numeric_cols, date_cols, text_cols = [], [], []
    for col in df.columns:
        kind = detect_field_type(df[col])
        if kind == "数值型":
            numeric_cols.append(col)
        elif kind == "日期型":
            date_cols.append(col)
        else:
            text_cols.append(col)

    if numeric_cols:
        result = format_numeric(result, numeric_cols, rule.decimal_places, rule.number_format)
    for col in date_cols:
        result = standardize_dates(result, col, rule.date_format)
    if rule.string_processing_mode and rule.string_processing_mode != "none":
        for col in text_cols:
            result = process_strings(result, col, rule.string_processing_mode)
    if rule.mapping and rule.mapping_columns:
        for col in rule.mapping_columns:
            if col in result.columns:
                result, _ = apply_mapping(result, col, rule.mapping)
    return result
