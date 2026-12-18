"""数据格式操作与数据内容处理模块。

包括：行列转换、枚举值替换、数值格式化、日期标准化、字符串处理、
缺失值统计与处理，以及按格式规则统一格式化数据。
"""
import os
import re
import warnings
from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np
import pandas as pd

from data_io import infer_field_type

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip_spaces", "filter_special")
TEXT_MARKING_MODES = ("none", "single", "double")
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日", "%Y%m%d", "%d/%m/%Y", "%m/%d/%Y")

_TEXT_MARKS = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


# ---------------------------------------------------------------------------
# 缺失值处理
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """使用统计量或邻近值填充指定字段的缺失值。

    method 取值：mean（均值）、median（中位数）、mode（众数）、
    zero（零值）、ffill（前向填充）、bfill（后向填充）。
    返回填充后的新 DataFrame（不修改原对象）。
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        numeric = _to_numeric(series).dropna()
        if numeric.empty:
            raise ValueError("该字段没有可用于计算统计量的数值。")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        result[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def fill_missing_constant(df: pd.DataFrame, column: str, value: str) -> pd.DataFrame:
    """使用自定义常量填充缺失值。"""
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    fill_value = value
    if pd.api.types.is_numeric_dtype(series):
        try:
            fill_value = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("数值字段的填充常量必须为数字。") from exc
    result[column] = series.fillna(fill_value)
    return result


def delete_missing_values(df: pd.DataFrame, column: Optional[str] = None) -> pd.DataFrame:
    """删除缺失值记录。column 为空时删除任意字段含缺失值的记录，否则仅检查该字段。"""
    if column is None:
        return df.dropna().reset_index(drop=True)
    _check_column(df, column)
    return df.dropna(subset=[column]).reset_index(drop=True)


def missing_by_field(df: pd.DataFrame) -> pd.DataFrame:
    """按字段统计缺失数量与缺失率。"""
    total = len(df)
    counts = df.isna().sum()
    rates = counts / total if total else counts * 0.0
    return pd.DataFrame({
        "field": list(df.columns),
        "missing_count": counts.astype(int).to_numpy(),
        "missing_rate": rates.astype(float).to_numpy(),
    })


def missing_by_record(df: pd.DataFrame) -> pd.DataFrame:
    """按记录（行）统计缺失字段数量与缺失率。"""
    counts = df.isna().sum(axis=1).astype(int)
    total_cols = df.shape[1]
    rates = counts / total_cols if total_cols else counts * 0.0
    return pd.DataFrame({
        "row_index": df.index.to_numpy(),
        "missing_count": counts.to_numpy(),
        "missing_rate": rates.astype(float).to_numpy(),
    })


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

def _mark_text(value, marking: str) -> str:
    if marking not in _TEXT_MARKS:
        raise ValueError("文本标记模式无效。")
    text = "" if pd.isna(value) else str(value)
    left, right = _TEXT_MARKS[marking]
    return f"{left}{text}{right}"


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  delimiter: str = ",", connector: str = ": ", prefix: str = "",
                  suffix: str = "", text_marking: str = "none",
                  include_key: bool = False) -> pd.DataFrame:
    """行转列（按键聚合）：同一聚合键下的多行值合并为一个单元格。

    每个值按 前缀 + 文本标记 + 后缀 处理后，使用 delimiter 连接；
    include_key 为 True 时，在结果前加上 聚合键 + connector。
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    if text_marking not in TEXT_MARKING_MODES:
        raise ValueError("文本标记模式无效。")
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{_mark_text(v, text_marking)}{suffix}" for v in group[value_column]]
        joined = delimiter.join(items)
        if include_key:
            joined = f"{key}{connector}{joined}"
        rows.append({key_column: key, value_column: joined})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df: pd.DataFrame, columns: list, delimiter: str = ",",
                  connector: str = ": ", prefix: str = "", suffix: str = "",
                  text_marking: str = "none", include_names: bool = False,
                  output_column: str = "行合并结果") -> pd.DataFrame:
    """列转行（逐行模式）：每行的指定字段合并为一段文本，结果追加为新列。

    include_names 为 True 时，每个字段前加上 字段名 + connector。
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for col in columns:
        _check_column(df, col)
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    if text_marking not in TEXT_MARKING_MODES:
        raise ValueError("文本标记模式无效。")
    texts = []
    for _, row in df[columns].iterrows():
        pieces = []
        for col in columns:
            piece = f"{prefix}{_mark_text(row[col], text_marking)}{suffix}"
            if include_names:
                piece = f"{col}{connector}{piece}"
            pieces.append(piece)
        texts.append(delimiter.join(pieces))
    result = df.copy()
    result[output_column] = texts
    return result


# ---------------------------------------------------------------------------
# 枚举值替换
# ---------------------------------------------------------------------------

def _read_csv_any(path: str) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法解析 CSV 映射文件的编码。")


def load_mapping_table(path: str) -> Dict[str, str]:
    """读取映射表（首行为表头，前两列分别为原值与新值）。"""
    cleaned = path.strip().strip('"').strip("'")
    if not cleaned or not os.path.isfile(cleaned):
        raise ValueError(f"映射文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(cleaned, dtype=str)
    elif ext == ".csv":
        table = _read_csv_any(cleaned)
    else:
        raise ValueError("映射文件仅支持 .xlsx、.xls 或 .csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    mapping: Dict[str, str] = {}
    for raw_key, raw_value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(raw_key):
            continue
        key = str(raw_key).strip()
        mapping[key] = "" if pd.isna(raw_value) else str(raw_value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """按映射表替换枚举值，未出现在映射表中的值保持不变。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_map)
    return result


# ---------------------------------------------------------------------------
# 数值格式化 / 日期标准化 / 字符串处理
# ---------------------------------------------------------------------------

def format_numbers(df: pd.DataFrame, column: str, decimal_places: int = 2,
                   number_format: str = "decimal") -> pd.DataFrame:
    """数值格式化：普通小数（decimal）、百分比（percent）、科学计数法（scientific）。"""
    _check_column(df, column)
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{number_format}")
    result = df.copy()
    original = result[column]
    numeric = _to_numeric(original)
    if number_format == "decimal":
        formatted = numeric.round(decimal_places)
    elif number_format == "percent":
        formatted = numeric.apply(
            lambda v: None if pd.isna(v) else f"{v * 100:.{decimal_places}f}%")
    else:
        formatted = numeric.apply(
            lambda v: None if pd.isna(v) else f"{v:.{decimal_places}e}")
    result[column] = formatted.where(numeric.notna(), original)
    return result


def _date_source_text(value):
    if pd.isna(value):
        return None
    if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
        if float(value).is_integer():
            return str(int(value))
    return str(value)


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """日期标准化：将字段统一输出为指定格式；无法解析的值保持原样。"""
    _check_column(df, column)
    if date_format not in DATE_FORMATS:
        raise ValueError(f"不支持的日期格式：{date_format}")
    result = df.copy()
    original = result[column]
    source = original.map(_date_source_text)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(source, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def _apply_string_mode(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip_spaces":
        return re.sub(r"\s+", "", text)
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：upper/lower/title（大小写）、strip_spaces（去除空格）、filter_special（过滤特殊字符）。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: _apply_string_mode(v, mode) if isinstance(v, str) else v)
    return result


# ---------------------------------------------------------------------------
# 统一格式化规则
# ---------------------------------------------------------------------------

@dataclass
class FormattingRule:
    """格式化规则配置。"""
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: Optional[str] = None
    string_processing_mode: Optional[str] = None

    def __post_init__(self):
        if not isinstance(self.decimal_places, int) or not 0 <= self.decimal_places <= 10:
            raise ValueError("小数位数必须为 0 到 10 之间的整数。")
        if self.number_format not in NUMBER_FORMATS:
            raise ValueError(f"不支持的数值格式：{self.number_format}")
        if self.date_format is not None and self.date_format not in DATE_FORMATS:
            raise ValueError(f"不支持的日期格式：{self.date_format}")
        if self.string_processing_mode is not None and self.string_processing_mode not in STRING_MODES:
            raise ValueError(f"不支持的字符串处理模式：{self.string_processing_mode}")


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理所有字段：数值型格式化、日期型标准化、分类型字符串处理。"""
    result = df.copy()
    for col in list(df.columns):
        field_type = infer_field_type(result[col])
        if field_type == "numerical":
            result = format_numbers(result, col, rule.decimal_places, rule.number_format)
        elif field_type == "date" and rule.date_format:
            result = standardize_dates(result, col, rule.date_format)
        elif field_type == "categorical" and rule.string_processing_mode:
            result = process_strings(result, col, rule.string_processing_mode)
    return result
