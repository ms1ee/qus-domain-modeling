"""Data format operations, missing value handling and formatting utilities."""

import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.analysis import is_numeric_series

DELIMITER_OPTIONS = [(",", "逗号 ,"), (";", "分号 ;"), (" ", "空格"), ("\t", "制表符 Tab")]
AUTO_DELIMITER = "auto"
TEXT_MARK_OPTIONS = [("none", "不加标记"), ("single", "单引号 'xxx'"), ("double", "双引号 \"xxx\"")]
NUMBER_FORMAT_OPTIONS = [
    ("decimal", "普通小数（四舍五入）"),
    ("percent", "百分比（如 12.35%）"),
    ("scientific", "科学计数法（如 1.23e+04）"),
]
STRING_MODE_OPTIONS = [
    ("upper", "转换为大写"),
    ("lower", "转换为小写"),
    ("title", "首字母大写"),
    ("strip", "去除首尾空格"),
    ("remove_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符（保留字母、数字、汉字）"),
]
ISO_DATE_FORMAT = "%Y-%m-%d"


@dataclass
class TransformationConfig:
    mode: str = "row_to_column"          # "row_to_column" or "column_to_row"
    aggregation_key: str = ""
    value_columns: List[str] = field(default_factory=list)
    delimiter: str = ","                 # used by column_to_row; "auto" recognises , ; space Tab
    connector: str = ""                  # used by row_to_column to join grouped values
    prefix: str = ""
    suffix: str = ""
    text_mark_mode: str = "none"         # none / single / double


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "ISO"
    string_processing_mode: str = "none"
    numeric_columns: List[str] = field(default_factory=list)
    date_columns: List[str] = field(default_factory=list)
    string_columns: List[str] = field(default_factory=list)
    mapping_columns: List[str] = field(default_factory=list)
    mapping: Dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Common helpers
# ---------------------------------------------------------------------------

def check_columns(df: pd.DataFrame, columns: Iterable) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(str(c) for c in missing)}")


def _to_text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def parse_dates(values: pd.Series) -> pd.Series:
    """Parse values to datetime, unparsable values become NaT."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(values, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(values, errors="coerce")


# ---------------------------------------------------------------------------
# Row-column transformation
# ---------------------------------------------------------------------------

def validate_text_mark(mode: str) -> None:
    if mode not in dict(TEXT_MARK_OPTIONS):
        raise ValueError(f"不支持的文本标记方式：{mode}")


def decorate_value(value, prefix: str = "", suffix: str = "", text_mark_mode: str = "none") -> str:
    validate_text_mark(text_mark_mode)
    text = _to_text(value)
    if text_mark_mode == "single":
        text = f"'{text}'"
    elif text_mark_mode == "double":
        text = f'"{text}"'
    return f"{prefix}{text}{suffix}"


def detect_delimiter(values: Iterable) -> str:
    """Recognise the most frequent common delimiter among comma/semicolon/space/Tab."""
    counts = {d: 0 for d, _ in DELIMITER_OPTIONS}
    for value in values:
        if pd.isna(value):
            continue
        text = _to_text(value)
        for d in counts:
            counts[d] += text.count(d)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def split_items(value, delimiter: str) -> List[str]:
    text = _to_text(value)
    if delimiter == AUTO_DELIMITER:
        parts = re.split(r"[,;\t ]+", text)
    elif delimiter == " ":
        parts = text.split()
    else:
        parts = text.split(delimiter)
    return [p.strip() for p in parts if p.strip() != ""]


def row_to_column(df: pd.DataFrame, key: str, value_columns: List[str], connector: str = "",
                  prefix: str = "", suffix: str = "", text_mark_mode: str = "none") -> pd.DataFrame:
    """Aggregate rows by key: values of each value column are joined into one row per key."""
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    check_columns(df, [key] + list(value_columns))
    if key in value_columns:
        raise ValueError("聚合关键字段不能同时作为值字段。")
    validate_text_mark(text_mark_mode)

    def joiner(series: pd.Series) -> str:
        items = [decorate_value(v, prefix, suffix, text_mark_mode) for v in series.dropna()]
        return connector.join(items)

    grouped = df.groupby(key, sort=False, dropna=False)[list(value_columns)].agg(joiner)
    return grouped.reset_index()


def column_to_row(df: pd.DataFrame, value_columns: List[str], key: Optional[str] = None,
                  delimiter: str = ",", prefix: str = "", suffix: str = "",
                  text_mark_mode: str = "none") -> pd.DataFrame:
    """Split delimited cell values into separate rows (row-by-row mode)."""
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    check_columns(df, ([key] if key else []) + list(value_columns))
    validate_text_mark(text_mark_mode)
    columns = ([key] if key else []) + ["来源字段", "值"]
    records = []
    for _, row in df.iterrows():
        for col in value_columns:
            value = row[col]
            if pd.isna(value):
                continue
            for item in split_items(value, delimiter):
                record = {}
                if key:
                    record[key] = row[key]
                record["来源字段"] = col
                record["值"] = decorate_value(item, prefix, suffix, text_mark_mode)
                records.append(record)
    return pd.DataFrame(records, columns=columns)


def apply_transformation(df: pd.DataFrame, config: TransformationConfig) -> pd.DataFrame:
    if config.mode == "row_to_column":
        return row_to_column(df, config.aggregation_key, config.value_columns,
                             config.connector, config.prefix, config.suffix,
                             config.text_mark_mode)
    if config.mode == "column_to_row":
        return column_to_row(df, config.value_columns, config.aggregation_key or None,
                             config.delimiter, config.prefix, config.suffix,
                             config.text_mark_mode)
    raise ValueError(f"不支持的转换模式：{config.mode}")


# ---------------------------------------------------------------------------
# Enumerated value replacement
# ---------------------------------------------------------------------------

def _read_csv_flexible(path: str) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别 CSV 文件编码，请使用 UTF-8 或 GBK 编码。")


def load_mapping_file(path: str) -> Dict[str, str]:
    """Load a mapping table: first row is header, first two columns are (original, replacement)."""
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        df = _read_csv_flexible(path)
    elif ext in (".xlsx", ".xls"):
        try:
            df = pd.read_excel(path, dtype=str)
        except ImportError as exc:
            raise ValueError("读取 .xls 映射表需要 xlrd 库，请改用 .xlsx 或 .csv。") from exc
    else:
        raise ValueError("映射表仅支持 .csv 或 .xlsx 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、替换值）。")
    df = df.iloc[:, :2].copy()
    df.columns = ["原值", "替换值"]
    df = df.dropna(subset=["原值"])
    mapping = {}
    for key, value in zip(df["原值"], df["替换值"]):
        key_text = str(key).strip()
        value_text = "" if pd.isna(value) else str(value).strip()
        mapping[key_text] = value_text
    if not mapping:
        raise ValueError("映射表中没有有效的键值对。")
    return mapping


def apply_mapping(df: pd.DataFrame, columns: List[str], mapping: Dict[str, str]) -> pd.DataFrame:
    check_columns(df, columns)
    if not mapping:
        raise ValueError("映射表为空，无法进行替换。")
    result = df.copy()
    for col in columns:
        result[col] = df[col].map(lambda v: v if pd.isna(v) else mapping.get(_to_text(v), v))
    return result


# ---------------------------------------------------------------------------
# Data formatting
# ---------------------------------------------------------------------------

def format_numeric(df: pd.DataFrame, columns: List[str], decimal_places: int = 2,
                   number_format: str = "decimal") -> pd.DataFrame:
    check_columns(df, columns)
    if number_format not in dict(NUMBER_FORMAT_OPTIONS):
        raise ValueError(f"不支持的数值格式：{number_format}")
    if not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    result = df.copy()
    for col in columns:
        raw = df[col]
        numeric = pd.to_numeric(raw, errors="coerce")
        if (numeric.isna() & raw.notna()).any():
            raise ValueError(f"字段 {col} 中包含非数值内容，无法格式化。")
        if number_format == "decimal":
            result[col] = numeric.round(decimal_places)
        elif number_format == "percent":
            result[col] = numeric.map(
                lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimal_places}f}%")
        else:
            result[col] = numeric.map(
                lambda v: np.nan if pd.isna(v) else f"{v:.{decimal_places}e}")
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "ISO") -> pd.DataFrame:
    check_columns(df, [column])
    fmt = ISO_DATE_FORMAT if str(date_format).upper() in ("ISO", "ISO8601", "ISO 8601") \
        else str(date_format)
    try:
        datetime(2000, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{fmt}") from exc
    series = df[column]
    parsed = parse_dates(series)
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


_STRING_FUNCS = {
    "upper": lambda t: t.upper(),
    "lower": lambda t: t.lower(),
    "title": lambda t: t.title(),
    "strip": lambda t: t.strip(),
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "filter_special": lambda t: re.sub(r"[^\w\s]", "", t),
}


def process_strings(df: pd.DataFrame, columns: List[str], mode: str) -> pd.DataFrame:
    check_columns(df, columns)
    if mode not in _STRING_FUNCS:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    for col in columns:
        result[col] = df[col].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    result = df
    if rule.mapping and rule.mapping_columns:
        result = apply_mapping(result, rule.mapping_columns, rule.mapping)
    if rule.numeric_columns:
        result = format_numeric(result, rule.numeric_columns, rule.decimal_places,
                                rule.number_format)
    for col in rule.date_columns:
        result = standardize_dates(result, col, rule.date_format)
    if rule.string_columns and rule.string_processing_mode != "none":
        result = process_strings(result, rule.string_columns, rule.string_processing_mode)
    return result


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, float]]:
    total = len(df)
    missing = df.isna().sum()
    rate = missing / total if total else missing * 0.0
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": [int(v) for v in missing.values],
        "缺失率": [float(v) for v in rate.values],
    })
    rows_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    record_stats = {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "含缺失值记录比例": (rows_with_missing / total) if total else 0.0,
    }
    return field_stats, record_stats


def delete_missing_rows(df: pd.DataFrame, columns: Optional[List[str]] = None) -> pd.DataFrame:
    if columns:
        check_columns(df, columns)
    return df.dropna(subset=columns or None).copy()


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: "mean" | "median" | "mode" | "value:<custom text>".
    Returns the filled DataFrame (a copy).
    """
    check_columns(df, [column])
    series = df[column]
    if method == "mean":
        if not is_numeric_series(series):
            raise ValueError("均值填充仅适用于数值字段。")
        fill_value = series.mean()
    elif method == "median":
        if not is_numeric_series(series):
            raise ValueError("中位数填充仅适用于数值字段。")
        fill_value = series.median()
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用于计算众数的有效值。")
        fill_value = modes.iloc[0]
    elif isinstance(method, str) and method.startswith("value:"):
        raw = method[len("value:"):]
        if is_numeric_series(series):
            try:
                fill_value = float(raw)
            except ValueError as exc:
                raise ValueError("数值字段的自定义填充值必须为数字。") from exc
        else:
            fill_value = raw
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    if pd.isna(fill_value):
        raise ValueError("无法计算有效的填充值（字段可能全部为空）。")
    result = df.copy()
    result[column] = series.fillna(fill_value)
    return result
