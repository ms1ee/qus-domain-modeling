"""数据格式操作模块：枚举值替换、数值格式化、日期标准化、字符串处理。"""

import os
import re
import warnings

import numpy as np
import pandas as pd

from .data_io import as_numeric

NUMERIC_MODES = ("decimal", "percent", "scientific")
NUMERIC_MODE_LABELS = {
    "decimal": "普通小数",
    "percent": "百分比",
    "scientific": "科学计数法",
}
DATE_FORMAT_CHOICES = [
    ("%Y-%m-%d", "2024-01-31"),
    ("%Y/%m/%d", "2024/01/31"),
    ("%Y年%m月%d日", "2024年01月31日"),
    ("%Y%m%d", "20240131"),
]
STRING_MODE_CHOICES = [
    ("upper", "转大写"),
    ("lower", "转小写"),
    ("title", "首字母大写"),
    ("strip_spaces", "去除所有空格"),
    ("filter_special", "过滤特殊字符(保留字母、数字、汉字)"),
]
STRING_MODES = tuple(value for value, _ in STRING_MODE_CHOICES)
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
MAPPING_FILE_EXTENSIONS = (".xlsx", ".xls", ".csv")
SPECIAL_CHAR_PATTERN = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]")


def _check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须为 pandas.DataFrame。")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _numeric_series(df, column):
    series = as_numeric(df[column])
    if series is None:
        raise ValueError(f"字段 {column} 不是数值型字段，无法执行该操作。")
    return series


def new_format_config():
    """创建空的导出格式规则配置。"""
    return {"mapping": None, "numeric": None, "date": None, "string": None}


def normalize_key(value):
    """统一映射键的表示形式，使 1、1.0、'1' 视为同一取值。"""
    if isinstance(value, (np.integer,)):
        return str(int(value))
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value).strip()


def handle_missing_values_fill(df, column, method):
    """对指定字段的缺失值进行填充，返回填充后的 DataFrame（不修改原对象）。

    method 取值：mean(均值)、median(中位数)、mode(众数)、zero(0)、ffill(前向)、bfill(后向)。
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    result = df.copy()
    if method in ("mean", "median", "zero"):
        series = _numeric_series(df, column)
        if method == "mean":
            fill_value = series.mean()
        elif method == "median":
            fill_value = series.median()
        else:
            fill_value = 0
        if pd.isna(fill_value):
            raise ValueError("字段无有效数值，无法计算填充值。")
        result[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = df[column].mode(dropna=True)
        if modes.empty:
            raise ValueError("字段无有效众数，无法填充。")
        result[column] = df[column].fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = df[column].ffill()
    else:
        result[column] = df[column].bfill()
    return result


def map_values(df, column, mapping):
    """按映射表替换字段中的枚举值，未命中的取值保持不变。"""
    _check_column(df, column)
    if not isinstance(mapping, dict):
        raise ValueError("映射表格式不正确。")
    lookup = {normalize_key(k): v for k, v in mapping.items()}

    def replace(value):
        if pd.api.types.is_scalar(value) and pd.isna(value):
            return value
        return lookup.get(normalize_key(value), value)

    result = df.copy()
    result[column] = df[column].map(replace)
    return result


def load_mapping_file(path):
    """读取映射表文件（第一列原值，第二列新值），返回字典。"""
    ext = os.path.splitext(path)[1].lower()
    if ext not in MAPPING_FILE_EXTENSIONS:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    try:
        if ext == ".csv":
            try:
                table = pd.read_csv(path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                table = pd.read_csv(path, encoding="gbk")
        else:
            engine = "openpyxl" if ext == ".xlsx" else "xlrd"
            table = pd.read_excel(path, engine=engine)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取映射表：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.api.types.is_scalar(old) and pd.isna(old):
            continue
        mapping[normalize_key(old)] = new
    if not mapping:
        raise ValueError("映射表中没有有效的映射规则。")
    return mapping


def format_numeric(df, column, decimals=2, mode="decimal"):
    """数值格式化：普通小数(float)、百分比(字符串)、科学计数法(字符串)。"""
    _check_column(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not isinstance(decimals, int) or isinstance(decimals, bool) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    series = _numeric_series(df, column)
    result = df.copy()
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
    else:
        result[column] = series.map(
            lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return result


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """日期标准化：无法识别的内容保持原样。"""
    _check_column(df, column)
    original = df[column]
    if original.notna().sum() == 0:
        return df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    if parsed.notna().sum() == 0:
        raise ValueError(f"字段 {column} 中没有可识别的日期内容。")
    formatted = parsed.dt.strftime(date_format)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def _transform_text(text, mode):
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip_spaces":
        return re.sub(r"\s+", "", text)
    return SPECIAL_CHAR_PATTERN.sub("", text)


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    result = df.copy()
    result[column] = df[column].map(
        lambda v: v if (pd.api.types.is_scalar(v) and pd.isna(v)) else _transform_text(str(v), mode))
    return result


def _safe_apply(func, df, *args):
    try:
        return func(df, *args)
    except ValueError:
        return df


def apply_format_config(df, config):
    """按导出格式规则配置处理 DataFrame，返回新对象。字段不存在或不适用的规则将被跳过。"""
    result = df.copy()
    if not config:
        return result
    mapping = config.get("mapping")
    if mapping and mapping.get("column") in result.columns:
        result = _safe_apply(map_values, result, mapping["column"], mapping["table"])
    numeric = config.get("numeric")
    if numeric:
        for column in numeric.get("columns", []):
            if column in result.columns:
                result = _safe_apply(format_numeric, result, column,
                                     numeric.get("decimals", 2), numeric.get("mode", "decimal"))
    date_rule = config.get("date")
    if date_rule:
        for column in date_rule.get("columns", []):
            if column in result.columns:
                result = _safe_apply(standardize_dates, result, column,
                                     date_rule.get("format", "%Y-%m-%d"))
    string_rule = config.get("string")
    if string_rule:
        for column in string_rule.get("columns", []):
            if column in result.columns:
                result = _safe_apply(process_strings, result, column,
                                     string_rule.get("mode", "strip_spaces"))
    return result
