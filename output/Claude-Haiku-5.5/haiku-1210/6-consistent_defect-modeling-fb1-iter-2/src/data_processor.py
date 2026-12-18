"""数据格式转换、格式化与清洗的核心处理函数。

所有函数均返回新的 DataFrame（不修改传入对象）。
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

NUMERIC_TYPE = "数值"
TEXT_TYPE = "文本"
DATE_TYPE = "日期"
CATEGORY_THRESHOLD = 10
FILL_METHODS = ("mean", "median", "mode")
TEXT_MARKING_MODES = ("none", "single", "double")
NUMBER_FORMATS = ("decimal", "percent", "scientific")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("none", "upper", "lower", "title", "remove_spaces", "filter_special")


@dataclass
class TransformationConfig:
    mode: str = "row_to_column"
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking: str = "none"


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "date"
    string_processing_mode: str = "none"
    enum_mappings: dict = field(default_factory=dict)  # {字段名: {源值: 目标值}}


# ---------------------------------------------------------------------------
# 类型识别与基础工具
# ---------------------------------------------------------------------------

def _check_columns(df: pd.DataFrame, *columns: str) -> None:
    for column in columns:
        if column not in df.columns:
            raise ValueError(f"字段不存在：{column}")


def _parse_dates(series: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(series, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(series, errors="coerce")


def infer_data_type(series: pd.Series) -> str:
    """识别字段类型：数值 / 日期 / 文本。"""
    valid = series.dropna()
    if valid.empty or pd.api.types.is_bool_dtype(valid):
        return TEXT_TYPE
    if pd.api.types.is_datetime64_any_dtype(valid):
        return DATE_TYPE
    if pd.api.types.is_numeric_dtype(valid):
        return NUMERIC_TYPE
    try:
        numeric = pd.to_numeric(valid, errors="coerce")
        if numeric.notna().all():
            return NUMERIC_TYPE
        parsed = _parse_dates(valid.astype(str))
        if parsed.notna().all():
            return DATE_TYPE
    except (TypeError, ValueError, OverflowError):
        pass
    return TEXT_TYPE


def is_numeric_column(series: pd.Series) -> bool:
    return infer_data_type(series) == NUMERIC_TYPE


def to_numeric_series(series: pd.Series) -> pd.Series:
    """转换为 float 序列，无法转换的值变为 NaN。"""
    return pd.to_numeric(series, errors="coerce").astype(float)


def count_distinct(series: pd.Series) -> int:
    return int(series.dropna().nunique())


def is_categorical_field(series: pd.Series) -> bool:
    """数值字段且唯一值数量不超过阈值时视为分类字段；文本字段不视为分类字段。"""
    return is_numeric_column(series) and count_distinct(series) <= CATEGORY_THRESHOLD


# ---------------------------------------------------------------------------
# 缺失值处理（按记录维度统计）
# ---------------------------------------------------------------------------

def missing_value_stats(df: pd.DataFrame) -> dict:
    total = len(df)
    missing_per_record = df.isna().sum(axis=1)
    records_with_missing = int((missing_per_record > 0).sum())
    distribution = {
        int(count): int(num)
        for count, num in missing_per_record.value_counts().sort_index().items()
    }
    return {
        "total_records": total,
        "records_with_missing": records_with_missing,
        "missing_record_proportion": (records_with_missing / total) if total else 0.0,
        "missing_count_distribution": distribution,
    }


def handle_missing_values_fill(df: pd.DataFrame, column: str, method) -> pd.DataFrame:
    """缺失值填充。

    method:
      - "mean" / "median"：仅适用于数值型字段；
      - "mode"：众数填充，适用于任意字段；
      - 其他值：自定义填充值（数值型字段转换为数值，其他字段按文本填充）。
    """
    _check_columns(df, column)
    result = df.copy()
    numeric_column = is_numeric_column(df[column])
    method_text = str(method).strip()
    method_key = method_text.lower()

    if method_key in ("mean", "median"):
        if not numeric_column:
            raise ValueError("均值与中位数填充仅适用于数值型字段。")
        numeric = to_numeric_series(result[column])
        value = numeric.mean() if method_key == "mean" else numeric.median()
        if pd.isna(value):
            raise ValueError("无法计算填充值（字段没有有效数据）。")
        result[column] = numeric.fillna(float(value))
        return result

    if method_key == "mode":
        base = to_numeric_series(result[column]) if numeric_column else result[column]
        valid = base.dropna()
        if valid.empty:
            raise ValueError("字段没有有效数据，无法计算众数。")
        value = valid.mode().iloc[0]
        result[column] = base.fillna(value)
        return result

    if numeric_column:
        try:
            value = float(method_text)
        except ValueError as exc:
            raise ValueError("填充方式无效，请输入 mean、median、mode 或数值型自定义值。") from exc
        if pd.isna(value):
            raise ValueError("自定义填充值无效。")
        result[column] = to_numeric_series(result[column]).fillna(value)
        return result

    result[column] = result[column].fillna(method_text)
    return result


def delete_missing_rows(df: pd.DataFrame, columns: list[str] | None = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为空时检查所有字段。"""
    if columns:
        _check_columns(df, *columns)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


# ---------------------------------------------------------------------------
# 数据格式操作
# ---------------------------------------------------------------------------

def _transform_text_mark(value, mode: str) -> str:
    text = str(value)
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    return text


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  delimiter: str = ",", connector: str = "",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合键分组，将同组的值合并为一个单元格。

    每个值形如 prefix + 值 + suffix；值之间使用 delimiter + connector 连接。
    """
    _check_columns(df, key_column, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if delimiter == "":
        raise ValueError("分隔符不能为空。")
    subset = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    join_text = delimiter + connector
    output_column = f"{value_column}_合并"
    records = []
    for key, group in subset.groupby(key_column, sort=False):
        items = [f"{prefix}{value}{suffix}" for value in group[value_column]]
        records.append({key_column: key, output_column: join_text.join(items)})
    return pd.DataFrame(records, columns=[key_column, output_column])


def column_to_row(df: pd.DataFrame, column: str, connector: str = "",
                  prefix: str = "", suffix: str = "",
                  text_marking: str = "none") -> pd.DataFrame:
    """列转行（逐行模式）：按行顺序取出字段值，以逗号连接为一个字符串。

    分隔符固定为逗号；connector 紧随逗号之后；可选单/双引号文本标记。
    """
    _check_columns(df, column)
    if text_marking not in TEXT_MARKING_MODES:
        raise ValueError("文本标记方式无效。")
    values = df[column].dropna()
    if values.empty:
        raise ValueError("该字段没有有效数据。")
    items = [f"{prefix}{_transform_text_mark(value, text_marking)}{suffix}" for value in values]
    joined = ("," + connector).join(items)
    return pd.DataFrame({f"{column}_逐行合并": [joined]})


def _lookup_key(value) -> list[str]:
    keys = [str(value)]
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        keys.append(str(int(value)))
    return keys


def replace_enum_values(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """枚举值替换：mapping 为 {源值: 目标值}。"""
    _check_columns(df, column)
    text_map = {str(key): value for key, value in mapping.items()}
    result = df.copy()

    def replace(value):
        if pd.isna(value):
            return value
        for key in _lookup_key(value):
            if key in text_map:
                return text_map[key]
        return value

    result[column] = result[column].map(replace)
    return result


def format_numeric_column(df: pd.DataFrame, column: str, decimal_places: int = 2,
                          number_format: str = "decimal") -> pd.DataFrame:
    """数值格式化：普通小数（四舍五入）、百分比、科学计数法。"""
    _check_columns(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式无效，请选择 decimal、percent 或 scientific。")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0-10 之间的整数。")
    result = df.copy()
    numeric = to_numeric_series(result[column])
    if number_format == "decimal":
        result[column] = numeric.round(decimal_places)
    elif number_format == "percent":
        result[column] = numeric.map(
            lambda x: f"{x * 100:.{decimal_places}f}%" if pd.notna(x) else np.nan)
    else:
        result[column] = numeric.map(
            lambda x: f"{x:.{decimal_places}e}" if pd.notna(x) else np.nan)
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "date") -> pd.DataFrame:
    """日期标准化为 ISO 8601 格式（YYYY-MM-DD 或 YYYY-MM-DDTHH:MM:SS）。无法解析的值保持原样。"""
    _check_columns(df, column)
    if date_format not in DATE_FORMATS:
        raise ValueError("日期格式无效，请选择 date 或 datetime。")
    result = df.copy()
    original = result[column]
    parsed = _parse_dates(original)
    formatted = parsed.dt.strftime(DATE_FORMATS[date_format])
    result[column] = formatted.where(parsed.notna(), original)
    return result


def _transform_text(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", text)
    return text


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_columns(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    result = df.copy()
    if mode == "none":
        return result
    result[column] = result[column].map(
        lambda x: _transform_text(str(x), mode) if pd.notna(x) else x)
    return result


def _maybe_mapping_format(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """依据格式化规则处理整张表（用于导出时应用格式化）。"""
    result = df.copy()
    types = {column: infer_data_type(df[column]) for column in df.columns}
    for column in df.columns:
        mapping = rule.enum_mappings.get(str(column))
        if mapping:
            result = replace_enum_values(result, column, mapping)
            continue
        if types[column] == NUMERIC_TYPE:
            result = format_numeric_column(result, column, rule.decimal_places, rule.number_format)
        elif types[column] == DATE_TYPE:
            result = standardize_dates(result, column, rule.date_format)
        elif types[column] == TEXT_TYPE and rule.string_processing_mode != "none":
            result = process_strings(result, column, rule.string_processing_mode)
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """应用完整的格式化规则（枚举替换、数值、日期、字符串处理）。"""
    return _maybe_mapping_format(df, rule)
