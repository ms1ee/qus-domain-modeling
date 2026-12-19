"""数据格式操作、缺失值处理与数据格式化模块。"""
import os
import re
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

DELIMITER_CANDIDATES = [",", ";", " ", "\t"]
TEXT_QUALIFIERS = ("none", "double", "single", "backtick")
NUMBER_FORMATS = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
DATE_FORMAT_CODES = {"ISO": "%Y-%m-%d", "ISO_DATETIME": "%Y-%m-%dT%H:%M:%S"}


@dataclass
class FormattingRule:
    """数据格式化规则（DataFormattingRule）。"""
    decimal_places: int = 2
    number_format: str = "fixed"
    date_format: str = "ISO"
    string_processing_mode: str = "none"


def _check_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{'、'.join(map(str, missing))}")


def _to_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_field, value_fields, connector=", ", prefix="", suffix=""):
    """行转列：按关键字段聚合，将每组的值字段用连接符拼接为一个单元格。"""
    if isinstance(value_fields, str):
        value_fields = [value_fields]
    value_fields = list(value_fields)
    _check_columns(df, [key_field] + value_fields)
    if not value_fields:
        raise ValueError("请至少选择一个值字段。")

    def _join(series):
        items = [f"{prefix}{_to_text(v)}{suffix}" for v in series.dropna()]
        return connector.join(items)

    grouped = df.groupby(key_field, sort=False)
    return grouped[value_fields].agg(_join).reset_index()


def detect_delimiter(series):
    """自动识别分隔符（逗号/分号/空格/Tab），返回出现记录数最多的分隔符。"""
    values = series.dropna().astype(str).head(500)
    if values.empty:
        return ","
    best, best_score = ",", 0
    for delimiter in DELIMITER_CANDIDATES:
        score = int(values.str.contains(delimiter, regex=False).sum())
        if score > best_score:
            best, best_score = delimiter, score
    return best


def _qualify(item, qualifier):
    if qualifier == "double":
        return f'"{item}"'
    if qualifier == "single":
        return f"'{item}'"
    if qualifier == "backtick":
        return f"`{item}`"
    return item


def column_to_row(df, column, delimiter=None, text_qualifier="none",
                  prefix="", connector="", suffix=""):
    """列转行：按分隔符拆分字段值，每个子值生成一行，其他字段保持复制。

    输出格式：前缀 + 中间连接符 + (按引号模式加引号的)值 + 后缀。
    """
    _check_columns(df, [column])
    if text_qualifier not in TEXT_QUALIFIERS:
        raise ValueError(f"不支持的文本标记模式：{text_qualifier}")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])

    def _split(value):
        if pd.isna(value):
            return [np.nan]
        parts = [p.strip() for p in str(value).split(delimiter)]
        parts = [p for p in parts if p != ""]
        return parts if parts else [np.nan]

    result = df.copy()
    result[column] = pd.Series([_split(v) for v in result[column]],
                               index=result.index, dtype=object)
    result = result.explode(column, ignore_index=True)

    def _format(value):
        if pd.isna(value):
            return value
        return f"{prefix}{connector}{_qualify(str(value), text_qualifier)}{suffix}"

    result[column] = result[column].map(_format)
    return result


# ---------------------------------------------------------------- 数据格式化

def map_enum_values(df, column, mapping):
    """枚举值替换：依据键值映射表替换字段中的值，未匹配的保持原值。"""
    _check_columns(df, [column])
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(_to_text(v), v))
    return result


def load_mapping_file(path):
    """读取映射文件（csv/xlsx/xls），第一列为原值、第二列为替换值。"""
    ext = os.path.splitext(path)[1].lower()
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    if ext == ".csv":
        raw = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        raw = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 csv、xlsx、xls 格式。")
    if raw.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：原值、替换值。")
    mapping = {}
    for old, new in raw.iloc[:, :2].itertuples(index=False):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def format_numbers(df, columns, decimal_places=2, number_format="fixed"):
    """数值格式化：普通小数、百分比或科学计数法。"""
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{number_format}")
    if decimal_places < 0:
        raise ValueError("小数位数不能为负数。")
    _check_columns(df, columns)
    result = df.copy()
    for col in columns:
        numeric = pd.to_numeric(result[col], errors="coerce")
        if number_format == "fixed":
            result[col] = numeric.round(decimal_places)
        elif number_format == "percent":
            result[col] = numeric.map(
                lambda v: f"{v * 100:.{decimal_places}f}%" if pd.notna(v) else np.nan)
        else:
            result[col] = numeric.map(
                lambda v: f"{v:.{decimal_places}e}" if pd.notna(v) else np.nan)
    return result


def standardize_dates(df, columns, date_format="ISO"):
    """日期标准化：ISO（YYYY-MM-DD）、ISO_DATETIME 或自定义 strftime 格式。"""
    fmt = DATE_FORMAT_CODES.get(date_format, date_format)
    _check_columns(df, columns)
    result = df.copy()
    for col in columns:
        parsed = pd.to_datetime(result[col], errors="coerce")
        result[col] = parsed.dt.strftime(fmt)
    return result


def _transform_text(text, mode):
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
    if mode == "filter_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)
    raise ValueError(f"不支持的字符串处理方式：{mode}")


def process_strings(df, columns, mode):
    """字符串处理：大小写转换、空格去除、特殊字符过滤。"""
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    _check_columns(df, columns)
    result = df.copy()
    for col in columns:
        result[col] = result[col].apply(
            lambda v: _transform_text(v, mode) if isinstance(v, str) else v)
    return result


def apply_formatting_rule(df, rule, mapping=None):
    """按格式化规则整体处理数据：数值、日期、枚举映射与字符串处理。"""
    result = df.copy()
    numeric_cols = [c for c in result.columns
                    if pd.api.types.is_numeric_dtype(result[c])
                    and not pd.api.types.is_bool_dtype(result[c])]
    if numeric_cols:
        result = format_numbers(result, numeric_cols, rule.decimal_places, rule.number_format)
    date_cols = [c for c in result.columns if pd.api.types.is_datetime64_any_dtype(result[c])]
    if date_cols:
        result = standardize_dates(result, date_cols, rule.date_format)
    object_cols = [c for c in result.columns if result[c].dtype == object]
    if mapping:
        for col in object_cols:
            result = map_enum_values(result, col, mapping)
    if rule.string_processing_mode not in ("", "none") and object_cols:
        result = process_strings(result, object_cols, rule.string_processing_mode)
    return result


# ---------------------------------------------------------------- 缺失值处理

def missing_statistics(df):
    """缺失值统计：返回 (按字段统计表, 按记录统计表)。"""
    total = len(df)
    by_field = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": [int(df[c].isna().sum()) for c in df.columns],
    })
    by_field["缺失率"] = by_field["缺失数"].map(lambda n: round(n / total, 4) if total else 0.0)
    missing_per_row = df.isna().sum(axis=1).values
    by_record = pd.DataFrame({
        "行索引": df.index,
        "缺失字段数": missing_per_row,
    })
    by_record["缺失率"] = by_record["缺失字段数"].map(
        lambda n: round(n / df.shape[1], 4) if df.shape[1] else 0.0)
    return by_field, by_record


def delete_missing(df, how="any", subset=None):
    """删除缺失值记录：how='any' 任一缺失即删除，'all' 全部缺失才删除。"""
    if how not in ("any", "all"):
        raise ValueError("删除规则只能为 any 或 all。")
    if subset:
        _check_columns(df, subset)
    return df.dropna(how=how, subset=subset).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """填充指定字段的缺失值。

    method 取值：mean（均值）、median（中位数）、mode（众数）、zero（填0）、
    ffill（前值填充）、bfill（后值填充）、constant:<值>（自定义常量）。
    返回填充后的 DataFrame（原 DataFrame 不被修改）。
    """
    _check_columns(df, [column])
    result = df.copy()
    series = result[column]
    is_num = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)

    if method.startswith("constant:"):
        raw = method.split(":", 1)[1]
        if is_num:
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError("数值字段的常量填充值必须为数字。") from exc
        else:
            value = raw
        filled = series.fillna(value)
    elif method in ("mean", "median", "zero"):
        if not is_num:
            raise ValueError("均值、中位数、填0 仅适用于数值字段。")
        if method == "mean":
            value = series.mean()
        elif method == "median":
            value = series.median()
        else:
            value = 0
        filled = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            return result
        filled = series.fillna(modes.iloc[0])
    elif method == "ffill":
        filled = series.ffill()
    elif method == "bfill":
        filled = series.bfill()
    else:
        raise ValueError(f"不支持的填充方式：{method}")

    result[column] = filled
    return result
