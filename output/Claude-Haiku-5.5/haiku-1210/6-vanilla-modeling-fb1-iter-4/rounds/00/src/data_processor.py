"""Row-column transformation, data formatting, and missing value handling."""
from __future__ import annotations

import re
import warnings

import numpy as np
import pandas as pd

from data_io import TYPE_CATEGORICAL, TYPE_DATE, TYPE_NUMERIC, infer_data_type, normalize_path
from models import FormattingRule

CUSTOM_PREFIX = "custom:"
DELIMITER_CHARS = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
TEXT_MARKS = {"none": "", "single": "'", "double": '"'}
NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODE_LABELS = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符",
}


def _require_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _check_text_mark(mark: str) -> None:
    if mark not in TEXT_MARKS:
        raise ValueError("文本标记方式无效，应为 none / single / double。")


def _decorate(item: str, prefix: str, suffix: str, mark: str) -> str:
    quote = TEXT_MARKS[mark]
    return f"{quote}{prefix}{item}{suffix}{quote}"


# ---------------------------------------------------------------- row / column

def detect_delimiter(series: pd.Series) -> str | None:
    """Automatically recognise the most frequent delimiter among comma/semicolon/space/Tab."""
    counts = {char: 0 for char in DELIMITER_CHARS.values()}
    for value in series.dropna().astype(str).head(500):
        for char in counts:
            counts[char] += value.count(char)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def row_to_column(df: pd.DataFrame, key_column, value_columns: list, connector: str = ",",
                  prefix: str = "", suffix: str = "", text_mark: str = "none") -> pd.DataFrame:
    """Merge rows sharing the same aggregation key; values are joined by the connector."""
    _require_column(df, key_column)
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for col in value_columns:
        _require_column(df, col)
    if key_column in value_columns:
        raise ValueError("聚合键字段不能同时作为值字段。")
    _check_text_mark(text_mark)

    def join_values(series: pd.Series) -> str:
        items = [_decorate(str(v).strip(), prefix, suffix, text_mark) for v in series.dropna()]
        return connector.join(items)

    grouped = df.groupby(key_column, sort=False, dropna=False)[list(value_columns)].agg(join_values)
    return grouped.reset_index()


def column_to_row(df: pd.DataFrame, column, delimiter: str | None = None, prefix: str = "",
                  suffix: str = "", text_mark: str = "none") -> pd.DataFrame:
    """Split delimited values of one column into separate rows (delimiter None = auto detect)."""
    _require_column(df, column)
    _check_text_mark(text_mark)
    delim = delimiter if delimiter is not None else detect_delimiter(df[column])
    if not delim:
        raise ValueError("未能自动识别分隔符，请手动指定分隔符后重试。")

    def split_value(value):
        if pd.isna(value):
            return [value]
        text = str(value)
        parts = text.split() if delim == " " else text.split(delim)
        parts = [p.strip() for p in parts if p.strip()]
        if not parts:
            return [value]
        return [_decorate(p, prefix, suffix, text_mark) for p in parts]

    result = df.copy()
    result[column] = result[column].apply(split_value)
    return result.explode(column, ignore_index=True)


# ---------------------------------------------------------------- formatting

def _map_value(value, mapping: dict[str, str]):
    if pd.isna(value):
        return value
    return mapping.get(str(value), value)


def replace_enum_values(df: pd.DataFrame, column, mapping: dict[str, str]) -> pd.DataFrame:
    _require_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    result = df.copy()
    result[column] = result[column].map(lambda v: _map_value(v, mapping))
    return result


def load_mapping_file(path: str) -> dict[str, str]:
    """Read a key-value mapping table (first row = header, column 1 = original, column 2 = new)."""
    path = normalize_path(path)
    if not path:
        raise ValueError("映射文件路径不能为空。")
    lowered = path.lower()
    try:
        if lowered.endswith((".xlsx", ".xls")):
            table = pd.read_excel(path, dtype=str)
        elif lowered.endswith(".csv"):
            try:
                table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
            except UnicodeDecodeError:
                table = pd.read_csv(path, dtype=str, encoding="gbk")
        else:
            raise ValueError("映射文件仅支持 .xlsx / .xls / .csv 格式。")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"映射文件不存在：{path}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    mapping: dict[str, str] = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系。")
    return mapping


def format_numeric(df: pd.DataFrame, column, decimals: int | None = 2,
                   number_format: str = "decimal") -> pd.DataFrame:
    _require_column(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数字格式无效，应为 decimal / percent / scientific。")
    d = 2 if decimals is None else int(decimals)
    result = df.copy()
    series = pd.to_numeric(result[column], errors="coerce")
    if number_format == "decimal":
        result[column] = series.round(d)
    else:
        def fmt(v):
            if pd.isna(v):
                return np.nan
            if number_format == "percent":
                return f"{v * 100:.{d}f}%"
            return f"{v:.{d}e}"

        result[column] = series.map(fmt)
    return result


def standardize_dates(df: pd.DataFrame, column, date_format: str = "iso") -> pd.DataFrame:
    """Convert dates to ISO 8601 ("iso") or to a custom strftime pattern."""
    _require_column(df, column)
    if not date_format:
        raise ValueError("日期格式不能为空。")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    valid = parsed.dropna()
    if date_format == "iso":
        has_time = bool((valid.dt.normalize() != valid).any()) if not valid.empty else False
        fmt = "%Y-%m-%dT%H:%M:%S" if has_time else "%Y-%m-%d"
    else:
        fmt = date_format
    out = parsed.dt.strftime(fmt)
    result[column] = out.where(parsed.notna(), np.nan)
    return result


_STRING_FUNCS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "trim": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", s),
}


def process_strings(df: pd.DataFrame, column, mode: str) -> pd.DataFrame:
    _require_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理模式无效。")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].apply(lambda v: func(str(v)) if not pd.isna(v) else v)
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a FormattingRule to every matching column of the frame."""
    result = df.copy()
    for column in list(result.columns):
        kind = infer_data_type(result[column])
        if kind == TYPE_NUMERIC and (rule.decimal_places is not None or rule.number_format):
            result = format_numeric(result, column, rule.decimal_places, rule.number_format or "decimal")
        elif kind == TYPE_DATE and rule.date_format:
            result = standardize_dates(result, column, rule.date_format)
        elif kind == TYPE_CATEGORICAL and rule.string_processing_mode:
            result = process_strings(result, column, rule.string_processing_mode)
    return result


# ---------------------------------------------------------------- missing values

def missing_value_statistics(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Missing statistics by field and by record."""
    total = len(df)
    missing_counts = df.isna().sum()
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": [int(v) for v in missing_counts.values],
        "缺失率(%)": [round(v / total * 100, 2) if total else 0.0 for v in missing_counts.values],
    })
    records_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    record_stats = {
        "总记录数": total,
        "含缺失值记录数": records_with_missing,
        "完整记录数": total - records_with_missing,
        "记录缺失率(%)": round(records_with_missing / total * 100, 2) if total else 0.0,
    }
    return field_stats, record_stats


def _convert_custom_value(raw: str, series: pd.Series):
    if pd.api.types.is_numeric_dtype(series):
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError(f"自定义值 '{raw}' 不是有效的数值。") from exc
        if pd.api.types.is_integer_dtype(series) and value.is_integer():
            return int(value)
        return value
    if pd.api.types.is_datetime64_any_dtype(series):
        parsed = pd.to_datetime(raw, errors="coerce")
        if pd.isna(parsed):
            raise ValueError(f"自定义值 '{raw}' 不是有效的日期。")
        return parsed
    return raw


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """Fill (mean / median / mode / custom:<value>) or drop ('drop') missing values of a column."""
    _require_column(df, column)
    method = str(method).strip()
    result = df.copy()
    if method == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)
    series = result[column]
    if method in ("mean", "median"):
        if infer_data_type(series) != TYPE_NUMERIC:
            raise ValueError("均值/中位数填充仅适用于数值型字段。")
        numeric = pd.to_numeric(series, errors="coerce")
        value = numeric.mean() if method == "mean" else numeric.median()
        if pd.isna(value):
            raise ValueError("该字段没有可用于计算的数值。")
        result[column] = numeric.fillna(value)
        return result
    if method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        result[column] = series.fillna(modes.iloc[0])
        return result
    if method.startswith(CUSTOM_PREFIX):
        value = _convert_custom_value(method[len(CUSTOM_PREFIX):], series)
        result[column] = series.fillna(value)
        return result
    raise ValueError(f"不支持的缺失值处理方法：{method}")
