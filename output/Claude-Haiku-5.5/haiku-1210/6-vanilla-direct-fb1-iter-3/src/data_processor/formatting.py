"""数据格式化：枚举值替换、数值格式化、日期标准化与字符串处理。"""
import os
import re
import warnings

import pandas as pd
from pandas.api.types import is_numeric_dtype

DATE_FORMATS = {"iso": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S"}
NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "trim": lambda s: re.sub(r"\s+", " ", s).strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "remove_special": lambda s: re.sub(r"[^\w\s]", "", s),
}


def _check_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _mapping_key(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def load_mapping_file(path: str) -> dict:
    """读取映射表：第一行为表头，第1列为原值，第2列为新值。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    lower = path.lower()
    if lower.endswith((".xlsx", ".xls")):
        table = pd.read_excel(path)
    elif lower.endswith(".csv"):
        try:
            table = pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, encoding="gbk")
    else:
        raise ValueError("映射表仅支持 .xlsx/.xls/.csv 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[_mapping_key(old)] = new
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系")
    return mapping


def replace_enum_values(df: pd.DataFrame, column, mapping: dict) -> pd.DataFrame:
    """按映射表替换枚举值，未在映射表中的值保持不变。"""
    _check_column(df, column)
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(_mapping_key(value), value)

    result[column] = result[column].map(_replace)
    return result


def format_numeric(df: pd.DataFrame, column, decimals: int = 2, mode: str = "decimal") -> pd.DataFrame:
    """数值格式化：decimal 保留小数位；percent 百分比字符串；scientific 科学计数法字符串。"""
    _check_column(df, column)
    if not is_numeric_dtype(df[column]):
        raise ValueError("仅数值型字段可以进行数值格式化")
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式化模式无效")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数")
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda x: x if pd.isna(x) else f"{x * 100:.{decimals}f}%")
    else:
        result[column] = series.map(
            lambda x: x if pd.isna(x) else f"{x:.{decimals}e}")
    return result


def standardize_dates(df: pd.DataFrame, column, fmt: str = "iso") -> pd.DataFrame:
    """日期标准化。fmt 可为 "iso"、"iso_datetime" 或自定义 strftime 格式。

    无法解析的值保持原样。
    """
    _check_column(df, column)
    out_fmt = DATE_FORMATS.get(fmt, fmt)
    if "%" not in out_fmt:
        raise ValueError("自定义日期格式需包含 strftime 占位符，例如 %Y/%m/%d")
    result = df.copy()
    series = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = []
    for original, value in zip(series, parsed):
        if pd.isna(value):
            formatted.append(original)
        else:
            formatted.append(value.strftime(out_fmt))
    result[column] = formatted
    return result


def process_strings(df: pd.DataFrame, column, mode: str) -> pd.DataFrame:
    """字符串处理：upper/lower/title/trim/remove_spaces/remove_special。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效")
    func = STRING_MODES[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result
