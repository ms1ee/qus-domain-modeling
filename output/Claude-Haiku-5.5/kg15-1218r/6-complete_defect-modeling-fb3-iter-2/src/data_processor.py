"""数据格式操作、缺失值处理、异常值处理与 Z-score 标准化。"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.analysis import iqr_bounds
from src.data_import import infer_data_type, load_table

CASE_MODES = ("none", "upper", "lower", "title")
NUMERIC_FORMATS = ("fixed", "percent", "scientific")
TEXT_MARK_MODES = ("single", "double", "none")


@dataclass
class TransformationConfig:
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_mark_mode: str = "none"


@dataclass
class FormattingRule:
    name: str = "默认规则"
    decimal_places: int | None = None
    numeric_format: str | None = None
    date_format: str | None = None
    mapping: dict | None = None
    case_conversion: str = "none"
    remove_spaces: bool = False
    filter_special_chars: bool = False


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """填充指定字段的缺失值。method 支持：mean、median、mode、ffill、bfill。"""
    _check_column(df, column)
    if not isinstance(method, str):
        raise TypeError("填充方法必须为字符串。")
    m = method.strip().lower()
    out = df.copy()
    series = out[column]
    if m in ("mean", "median"):
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.dropna().empty:
            raise ValueError("该字段没有可用于计算的数值，无法使用均值或中位数填充。")
        value = numeric.mean() if m == "mean" else numeric.median()
        out[column] = numeric.fillna(value)
    elif m == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段全部为缺失值，无法计算众数。")
        out[column] = series.fillna(modes.iloc[0])
    elif m == "ffill":
        out[column] = series.ffill()
    elif m == "bfill":
        out[column] = series.bfill()
    else:
        raise ValueError("不支持的填充方法，可选：mean、median、mode、ffill、bfill。")
    return out


def fill_constant(df, column, value) -> pd.DataFrame:
    """使用自定义常量填充缺失值。"""
    _check_column(df, column)
    out = df.copy()
    series = out[column]
    if pd.api.types.is_numeric_dtype(series):
        try:
            value = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("数值型字段的填充常量必须为数字。") from exc
    out[column] = series.fillna(value)
    return out


def delete_missing_rows(df, columns=None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为 None 时检查所有字段。"""
    if columns is not None:
        for c in columns:
            _check_column(df, c)
    return df.dropna(subset=columns).copy()


def missing_statistics(df) -> dict:
    """按字段与按记录统计缺失值数量。记录行号从 1 开始。"""
    by_field = {str(c): int(df[c].isna().sum()) for c in df.columns}
    per_record = df.isna().sum(axis=1).to_numpy()
    by_record = {int(i) + 1: int(n) for i, n in enumerate(per_record) if n > 0}
    return {
        "by_field": by_field,
        "by_record": by_record,
        "total_records": len(df),
        "records_with_missing": len(by_record),
        "total_missing": int(df.isna().sum().sum()),
    }


# ---------------------------------------------------------------- 异常值与标准化

def handle_outliers(df, column, action, replacement=None) -> pd.DataFrame:
    """
    IQR 异常值处理。action:
      mark    - 新增 '<字段>_异常标记' 布尔列
      clip    - 截断至 IQR 上下界
      replace - 替换为指定数值（replacement 必填）
      delete  - 删除异常值所在记录
    """
    _check_column(df, column)
    lower, upper = iqr_bounds(df, column)
    s = pd.to_numeric(df[column], errors="coerce")
    mask = (s.notna() & ((s < lower) | (s > upper))).to_numpy()
    out = df.copy()
    if action == "mark":
        out[f"{column}_异常标记"] = mask
    elif action == "clip":
        out[column] = s.clip(lower, upper).to_numpy()
    elif action == "replace":
        if replacement is None:
            raise ValueError("替换异常值时必须提供替换数值。")
        out[column] = s.where(~mask, float(replacement)).to_numpy()
    elif action == "delete":
        out = df.loc[~mask].copy()
    else:
        raise ValueError("不支持的异常值处理方式。")
    return out


def zscore_normalize(df, column):
    """Z-score 标准化，结果写入新列 '<字段>_zscore'，返回 (DataFrame, {mean, standardDeviation})。"""
    _check_column(df, column)
    s = pd.to_numeric(df[column], errors="coerce")
    mean = float(s.mean())
    std = float(s.std())
    if not np.isfinite(std) or std == 0:
        raise ValueError("标准差为 0 或有效数据不足，无法进行 Z-score 标准化。")
    out = df.copy()
    out[f"{column}_zscore"] = ((s - mean) / std).to_numpy()
    return out, {"mean": mean, "standardDeviation": std}


# ---------------------------------------------------------------- 格式化

def replace_with_mapping(df, column, mapping: dict) -> pd.DataFrame:
    """依据映射表替换枚举值，未匹配的值保持不变。"""
    _check_column(df, column)
    normalized = {str(k).strip(): ("" if v is None else str(v)) for k, v in mapping.items()}
    out = df.copy()
    out[column] = out[column].map(
        lambda x: normalized.get(str(x).strip(), x) if pd.notna(x) else x
    )
    return out


def load_mapping_table(file_path: str) -> dict:
    """读取映射表（首列为源值，次列为目标值，第一行为表头）。"""
    df = load_table(file_path)
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列：源值、目标值。")
    df = df.iloc[:, :2]
    df.columns = ["source", "target"]
    df = df.dropna(subset=["source"])
    return {str(s).strip(): ("" if pd.isna(t) else str(t))
            for s, t in zip(df["source"], df["target"])}


def format_numeric(df, column, decimal_places: int = 2, numeric_format: str = "fixed") -> pd.DataFrame:
    """数值格式化：fixed（保留小数）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    _check_column(df, column)
    if numeric_format not in NUMERIC_FORMATS:
        raise ValueError("数值格式仅支持 fixed、percent、scientific。")
    if not isinstance(decimal_places, int) or decimal_places < 0:
        raise ValueError("小数位数必须为非负整数。")
    d = decimal_places
    values = pd.to_numeric(df[column], errors="coerce")
    out = df.copy()
    if numeric_format == "fixed":
        out[column] = values.round(d)
    elif numeric_format == "percent":
        out[column] = values.map(lambda v: f"{v * 100:.{d}f}%" if pd.notna(v) else None)
    else:
        out[column] = values.map(lambda v: f"{v:.{d}e}" if pd.notna(v) else None)
    return out


def standardize_dates(df, column, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：无法解析的值保持原样。"""
    _check_column(df, column)
    out = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(out[column], errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    out[column] = formatted.where(parsed.notna(), out[column].astype(object))
    return out


def process_strings(df, column, case_conversion: str = "none",
                    remove_spaces: bool = False, filter_special_chars: bool = False) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空白、过滤特殊字符（保留字母、数字、汉字、下划线与空白）。"""
    _check_column(df, column)
    if case_conversion not in CASE_MODES:
        raise ValueError("大小写转换方式不合法。")

    def _process(value):
        if pd.isna(value):
            return value
        text = str(value)
        if filter_special_chars:
            text = re.sub(r"[^\w\s]", "", text)
        if remove_spaces:
            text = re.sub(r"\s+", "", text)
        if case_conversion == "upper":
            text = text.upper()
        elif case_conversion == "lower":
            text = text.lower()
        elif case_conversion == "title":
            text = text.title()
        return text

    out = df.copy()
    out[column] = out[column].map(_process)
    return out


# ---------------------------------------------------------------- 行列转换

def _mark(value, mode: str) -> str:
    text = "" if pd.isna(value) else str(value)
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def row_to_column(df, key_columns: list[str], value_column: str,
                  config: TransformationConfig) -> pd.DataFrame:
    """行转列：按聚合键分组，将值字段按分隔符合并为一个字符串。多个聚合键时用连接符生成“聚合键”列。"""
    keys = list(key_columns)
    for c in keys + [value_column]:
        _check_column(df, c)
    if value_column in keys:
        raise ValueError("值字段不能同时作为聚合键。")
    result_col = f"{value_column}_合并"
    rows = []
    for key_val, group in df.groupby(keys, dropna=False, sort=False):
        key_tuple = key_val if isinstance(key_val, tuple) else (key_val,)
        items = [f"{config.prefix}{v}{config.suffix}"
                 for v in group[value_column].dropna().astype(str)]
        record = dict(zip(keys, key_tuple))
        if len(keys) > 1:
            record["聚合键"] = config.connector.join("" if pd.isna(k) else str(k) for k in key_tuple)
        record[result_col] = config.delimiter.join(items)
        rows.append(record)
    columns = keys + (["聚合键"] if len(keys) > 1 else []) + [result_col]
    return pd.DataFrame(rows, columns=columns)


def column_to_row(df, value_columns: list[str], config: TransformationConfig) -> pd.DataFrame:
    """列转行（逐行模式）：每行将各字段转为“字段名+连接符+前缀+值+后缀”，按分隔符拼接，支持文本标记。"""
    for c in value_columns:
        _check_column(df, c)
    rows = []
    for idx, values in enumerate(df[value_columns].itertuples(index=False, name=None), start=1):
        items = [
            f"{col}{config.connector}{config.prefix}{_mark(val, config.text_mark_mode)}{config.suffix}"
            for col, val in zip(value_columns, values)
        ]
        rows.append({"行号": idx, "转换结果": config.delimiter.join(items)})
    return pd.DataFrame(rows, columns=["行号", "转换结果"])


# ---------------------------------------------------------------- 综合格式化规则

def apply_formatting_rule(df, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理数据：枚举替换、数值格式化、日期标准化、字符串处理。"""
    out = df.copy()
    types = {c: infer_data_type(df[c]) for c in df.columns}
    for col in df.columns:
        dtype = types[col]
        if dtype == "categorical" and rule.mapping:
            out = replace_with_mapping(out, col, rule.mapping)
        if dtype == "numerical" and (rule.decimal_places is not None or rule.numeric_format):
            out = format_numeric(
                out, col,
                rule.decimal_places if rule.decimal_places is not None else 2,
                rule.numeric_format or "fixed",
            )
        if dtype == "date" and rule.date_format:
            out = standardize_dates(out, col, rule.date_format)
        if dtype == "categorical" and (rule.case_conversion != "none"
                                       or rule.remove_spaces or rule.filter_special_chars):
            out = process_strings(out, col, rule.case_conversion,
                                  rule.remove_spaces, rule.filter_special_chars)
    return out
