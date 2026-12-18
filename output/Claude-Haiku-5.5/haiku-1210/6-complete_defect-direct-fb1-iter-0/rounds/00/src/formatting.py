"""数据格式操作模块：枚举值映射、数值格式化、日期标准化、字符串处理。"""

import os
import re

import pandas as pd

from src.data_io import infer_column_type, NUMERIC, DATE, CATEGORICAL

DATE_FORMAT_OPTIONS = [
    ("YYYY-MM-DD", "%Y-%m-%d"),
    ("YYYY/MM/DD", "%Y/%m/%d"),
    ("YYYYMMDD", "%Y%m%d"),
    ("YYYY年MM月DD日", "%Y年%m月%d日"),
]

STRING_MODE_LABELS = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "strip": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符",
}

NUMERIC_MODE_LABELS = {
    "decimal": "保留指定小数位",
    "percent": "百分比显示",
    "scientific": "科学计数法",
}


def _check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def load_mapping_file(path):
    """读取映射文件（.xlsx/.csv），第一列为原值，第二列为替换值，返回字典。"""
    cleaned = os.path.expanduser(str(path).strip().strip('"').strip("'"))
    if not os.path.isfile(cleaned):
        raise FileNotFoundError(f"映射文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext == ".xlsx":
        df = pd.read_excel(cleaned, dtype=str)
    elif ext == ".csv":
        df = pd.read_csv(cleaned, encoding="utf-8-sig", dtype=str)
    else:
        raise ValueError("映射文件仅支持 .xlsx 或 .csv 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：原值与替换值。")
    mapping = {}
    for key, value in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = value
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def apply_mapping(df, column, mapping):
    """按映射表替换字段中的枚举值，未匹配的值保持不变。"""
    _check_column(df, column)
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_map)
    return result


def format_numeric(df, column, mode="decimal", decimals=2):
    """数值格式化。mode: 'decimal' 保留小数；'percent' 百分比字符串；'scientific' 科学计数法字符串。"""
    _check_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段『{column}』不是数值字段。")
    decimals = int(decimals)
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda x: "" if pd.isna(x) else f"{x * 100:.{decimals}f}%"
        )
    elif mode == "scientific":
        result[column] = series.map(
            lambda x: "" if pd.isna(x) else f"{x:.{decimals}e}"
        )
    else:
        raise ValueError("数值格式化方式只能为 'decimal'、'percent' 或 'scientific'。")
    return result


def standardize_dates(df, column, fmt):
    """日期标准化为指定格式，无法解析的值保持原样。"""
    _check_column(df, column)
    result = df.copy()
    original = result[column]
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), original)
    return result


def _filter_special(text):
    return re.sub(r"[^\w\s]", "", text)


_STRING_FUNCS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "strip": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": _filter_special,
}


def string_process(df, column, mode):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda v: func(v) if isinstance(v, str) else v
    )
    return result


def apply_format_config(df, config, column_types=None):
    """按格式化参数配置批量处理数据（用于导出时）。

    config 键：decimals（int 或 None）、date_format（str 或 None）、string_mode（str 或 None）。
    column_types 为字段类型字典，缺省时逐字段推断。
    """
    result = df.copy()
    decimals = config.get("decimals")
    date_format = config.get("date_format")
    string_mode = config.get("string_mode")
    for col in result.columns:
        col_type = (column_types or {}).get(col) or infer_column_type(result[col])
        if col_type == NUMERIC and decimals is not None and pd.api.types.is_numeric_dtype(result[col]):
            result[col] = result[col].round(int(decimals))
        elif col_type == DATE and date_format:
            result = standardize_dates(result, col, date_format)
        elif col_type == CATEGORICAL and string_mode and string_mode != "none":
            result = string_process(result, col, string_mode)
    return result
