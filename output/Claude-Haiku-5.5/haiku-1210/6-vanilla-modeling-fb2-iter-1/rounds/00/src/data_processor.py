"""数据格式操作（行列转换、格式化、枚举替换、字符串处理）与缺失值处理。"""

import datetime as dt
import os
import re
import warnings
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from data_io import NUMERICAL, DATE, infer_field_type

MISSING_FILL_METHODS = ("mean", "median", "mode")
DELIMITERS = (",", ";", " ", "\t")
TEXT_MARK_MODES = ("none", "single", "double")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("none", "upper", "lower", "title", "remove_spaces", "filter_special")
ISO_DATE_FORMAT = "%Y-%m-%d"


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError("字段“%s”不存在" % column)


def _is_numeric_column(df, column):
    return infer_field_type(df[column]) == NUMERICAL


# ---------------------------------------------------------------- 缺失值处理

def missing_statistics(df):
    """返回字段维度与记录维度的缺失统计。"""
    total = len(df)
    rows = []
    for col in df.columns:
        miss = int(df[col].isna().sum())
        rows.append({
            "字段": col,
            "缺失数": miss,
            "缺失率": round(miss / total, 4) if total else 0.0,
        })
    field_df = pd.DataFrame(rows, columns=["字段", "缺失数", "缺失率"])
    per_record = df.isna().sum(axis=1)
    with_missing = int((per_record > 0).sum())
    summary = {
        "总记录数": total,
        "含缺失值记录数": with_missing,
        "完整记录数": int((per_record == 0).sum()),
        "记录缺失率": round(with_missing / total, 4) if total else 0.0,
    }
    return field_df, summary


def handle_missing_values_fill(df, column, method):
    """使用均值/中位数/众数或自定义值填充指定字段的缺失值，返回新 DataFrame。"""
    _require_column(df, column)
    series = df[column]
    text = str(method).strip()
    key = text.lower()
    if key in ("mean", "median"):
        if not _is_numeric_column(df, column):
            raise ValueError("字段“%s”不是数值型，无法使用%s填充"
                             % (column, "均值" if key == "mean" else "中位数"))
        numeric = pd.to_numeric(series, errors="coerce")
        fill_value = numeric.mean() if key == "mean" else numeric.median()
    elif key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("字段“%s”没有可用于填充的众数" % column)
        fill_value = modes.iloc[0]
    else:
        if text == "":
            raise ValueError("自定义填充值不能为空")
        if _is_numeric_column(df, column):
            try:
                fill_value = float(text)
            except ValueError:
                raise ValueError("数值型字段的自定义填充值必须为数字")
        else:
            fill_value = text
    if pd.isna(fill_value):
        raise ValueError("无法计算有效的填充值（字段可能全部缺失）")
    result = df.copy()
    result[column] = series.fillna(fill_value)
    return result


def delete_missing_records(df, columns=None):
    """删除在指定字段（默认全部字段）中存在缺失值的记录。"""
    if columns:
        for col in columns:
            _require_column(df, col)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def delete_missing_fields(df, threshold=1.0):
    """删除缺失率不低于阈值的字段。"""
    if not 0 <= threshold <= 1:
        raise ValueError("缺失率阈值必须在 0 到 1 之间")
    total = len(df)
    if total == 0:
        return df.copy()
    rates = df.isna().sum() / total
    keep = [c for c in df.columns if rates[c] < threshold]
    return df[keep].copy()


# ---------------------------------------------------------------- 行列转换

def detect_delimiter(series):
    """自动识别字段中出现最频繁的分隔符（逗号/分号/空格/Tab）。"""
    text = series.dropna().astype(str)
    if text.empty:
        return None
    counts = {d: int(text.str.count(re.escape(d)).sum()) for d in DELIMITERS}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def _split_pattern(delimiter):
    if delimiter == " ":
        return r"\s+"
    return re.escape(delimiter)


def wrap_text_mark(text, mode):
    """按文本标记模式包裹文本：none / single（单引号）/ double（双引号）。"""
    if mode == "single":
        return "'%s'" % text
    if mode == "double":
        return '"%s"' % text.replace('"', '""')
    return text


def column_to_row(df, column, delimiter=None, prefix="", suffix="", text_mark="none"):
    """列转行（逐行模式）：将单元格中的多个分隔项拆分为多行。"""
    _require_column(df, column)
    if text_mark not in TEXT_MARK_MODES:
        raise ValueError("文本标记模式无效")
    delim = delimiter if delimiter else detect_delimiter(df[column])
    if not delim:
        raise ValueError("无法自动识别分隔符，请手动指定分隔符")
    pattern = _split_pattern(delim)
    prefix = str(prefix or "")
    suffix = str(suffix or "")

    def split_cell(value):
        if pd.isna(value):
            return [np.nan]
        parts = [p.strip() for p in re.split(pattern, str(value))]
        parts = [p for p in parts if p]
        return parts if parts else [np.nan]

    def format_item(item):
        if pd.isna(item):
            return item
        return wrap_text_mark(prefix + str(item) + suffix, text_mark)

    result = df.copy()
    result[column] = result[column].map(split_cell)
    result = result.explode(column, ignore_index=True)
    result[column] = result[column].map(format_item)
    return result


def row_to_column(df, key_columns, value_columns, connector=", ", prefix="", suffix=""):
    """行转列：按聚合键分组，将值字段的多行值用连接符合并为一个单元格。"""
    if not key_columns or not value_columns:
        raise ValueError("请至少指定一个聚合键字段和一个值字段")
    overlap = set(key_columns) & set(value_columns)
    if overlap:
        raise ValueError("聚合键字段与值字段不能重复：%s" % "、".join(sorted(overlap)))
    for col in list(key_columns) + list(value_columns):
        _require_column(df, col)
    connector = str(connector)
    prefix = str(prefix or "")
    suffix = str(suffix or "")
    work = df[list(key_columns) + list(value_columns)].copy()
    for col in key_columns:
        work[col] = work[col].map(lambda v: "(空)" if pd.isna(v) else v)
    for col in value_columns:
        work[col] = work[col].map(lambda v: "" if pd.isna(v) else prefix + str(v) + suffix)

    def join_values(series):
        return connector.join(v for v in series if v != "")

    grouped = work.groupby(list(key_columns), sort=False)[list(value_columns)].agg(join_values)
    return grouped.reset_index()


# ---------------------------------------------------------------- 数据格式化

def format_numeric_column(df, column, number_format="decimal", decimal_places=2):
    """数值格式化：小数位、百分比、科学计数法。"""
    _require_column(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式类型无效")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数")
    if not _is_numeric_column(df, column):
        raise ValueError("字段“%s”不是数值型字段" % column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    result = df.copy()
    if number_format == "decimal":
        result[column] = numeric.round(decimal_places)
    elif number_format == "percent":
        result[column] = numeric.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimal_places}f}%")
    else:
        result[column] = numeric.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimal_places}e}")
    return result


def standardize_date_column(df, column, date_format="ISO"):
    """日期标准化：ISO 8601（YYYY-MM-DD）或自定义 strftime 格式。"""
    _require_column(df, column)
    fmt = ISO_DATE_FORMAT if str(date_format).upper() == "ISO" else str(date_format)
    try:
        dt.datetime(2000, 1, 2, 3, 4, 5).strftime(fmt)
    except ValueError:
        raise ValueError("日期格式无效")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def replace_enum_values(df, column, mapping):
    """枚举值替换：按映射表 {原值: 新值} 替换字段取值。"""
    _require_column(df, column)
    if not mapping:
        raise ValueError("映射表为空")
    lookup = {str(k): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = df[column].map(
        lambda v: v if pd.isna(v) else lookup.get(str(v), v))
    return result


def load_mapping_file(path):
    """读取映射文件（csv/xlsx/xls），第一列为原值，第二列为新值。"""
    if not path or not os.path.isfile(path):
        raise ValueError("映射文件不存在：%s" % path)
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            table = pd.read_csv(path, header=None, dtype=str, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, header=None, dtype=str)
        else:
            raise ValueError("映射文件仅支持 csv / xlsx / xls 格式")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("读取映射文件失败（%s）" % exc)
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录")
    return mapping


def process_string_column(df, column, mode="none"):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效")
    if mode == "none":
        return df.copy()
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: re.sub(r"[^\w\u4e00-\u9fff\s]", "", s),
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


@dataclass
class FormattingRule:
    """综合格式化规则。"""
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "ISO"
    string_mode: str = "none"
    mapping: Optional[dict] = None


def apply_formatting_rule(df, rule):
    """按综合规则对所有字段进行格式化，返回新 DataFrame。"""
    result = df.copy()
    for col in list(result.columns):
        ctype = infer_field_type(result[col])
        if ctype == NUMERICAL:
            result = format_numeric_column(result, col, rule.number_format, rule.decimal_places)
        elif ctype == DATE:
            result = standardize_date_column(result, col, rule.date_format)
        else:
            if rule.mapping:
                result = replace_enum_values(result, col, rule.mapping)
            if rule.string_mode != "none":
                result = process_string_column(result, col, rule.string_mode)
    return result
