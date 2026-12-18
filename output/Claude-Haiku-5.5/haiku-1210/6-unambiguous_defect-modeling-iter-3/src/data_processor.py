"""数据格式操作与数据内容清洗模块。"""
import os
import re
import warnings
from datetime import datetime

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from analysis import iqr_bounds

SUPPORTED_DELIMITER_SYMBOLS = (",", ";", " ", "\t")
QUOTE_MODES = ("none", "double", "single", "double_if_needed")
OUTLIER_HANDLING_MODES = ("mark", "remove", "clip", "median", "nan")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMERIC_MODES = ("decimal", "percent", "scientific")
BASIC_MISSING_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill", "drop")

_SPECIAL_CHAR_PATTERN = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\s]")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def _check_numeric(df, column):
    _check_column(df, column)
    series = df[column]
    if not is_numeric_dtype(series) or is_bool_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值类型")


# ---------------------------------------------------------------- 缺失值统计

def missing_stats_by_field(df):
    """按字段统计缺失数量与缺失率。"""
    total = len(df)
    counts = df.isna().sum()
    rows = []
    for column in df.columns:
        count = int(counts[column])
        rate = count / total if total else 0.0
        rows.append({"字段": str(column), "缺失数": count, "缺失率": rate})
    return pd.DataFrame(rows, columns=["字段", "缺失数", "缺失率"])


def missing_stats_by_record(df):
    """按记录统计含缺失值的记录情况。"""
    total = len(df)
    rows_with_missing = int(df.isna().any(axis=1).sum())
    return {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "含缺失值记录比例": rows_with_missing / total if total else 0.0,
        "缺失单元格总数": int(df.isna().sum().sum()),
    }


# ---------------------------------------------------------------- 缺失值处理

def handle_missing_values_fill(df, column, method):
    """缺失值处理：mean/median/mode/zero/ffill/bfill/drop，返回处理后的 DataFrame。"""
    _check_column(df, column)
    if method not in BASIC_MISSING_METHODS:
        raise ValueError(f"不支持的缺失值处理方式：{method}")
    result = df.copy()
    series = result[column]

    if method == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)
    if method == "ffill":
        result[column] = series.ffill()
        return result
    if method == "bfill":
        result[column] = series.bfill()
        return result

    numeric = is_numeric_dtype(series) and not is_bool_dtype(series)
    if method in ("mean", "median", "zero") and not numeric:
        raise ValueError(f"字段 '{column}' 不是数值类型，不能使用 {method} 填充")
    if method == "mean":
        fill = series.mean()
    elif method == "median":
        fill = series.median()
    elif method == "zero":
        fill = 0
    else:
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError(f"字段 '{column}' 没有可用的众数（全部为空）")
        fill = modes.iloc[0]
    if pd.isna(fill):
        raise ValueError(f"字段 '{column}' 没有有效数据，无法计算填充值")
    result[column] = series.fillna(fill)
    return result


def fill_missing_constant(df, column, value):
    """使用用户指定的常量填充缺失值。"""
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    if is_numeric_dtype(series) and not is_bool_dtype(series):
        try:
            fill = float(value)
        except ValueError as exc:
            raise ValueError("数值字段的填充值必须为数字") from exc
    else:
        fill = value
    result[column] = series.fillna(fill)
    return result


# ---------------------------------------------------------------- 异常值处理

def handle_outliers(df, column, handling="mark"):
    """依据 IQR 规则处理异常值：mark / remove / clip / median / nan。"""
    _check_numeric(df, column)
    if handling not in OUTLIER_HANDLING_MODES:
        raise ValueError(f"不支持的异常值处理方式：{handling}")
    series = df[column]
    lower, upper, _, _ = iqr_bounds(series)
    outlier = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_outlier"] = outlier
    elif handling == "remove":
        result = result[~outlier].reset_index(drop=True)
    elif handling == "clip":
        result[column] = series.clip(lower, upper)
    elif handling == "median":
        result.loc[outlier, column] = series.median()
    else:
        result.loc[outlier, column] = np.nan
    return result


def zscore_normalize(df, column, threshold=3.0):
    """Z-score 标准化，新增标准化列与超过阈值的异常标记列。"""
    _check_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0")
    series = df[column].astype(float)
    std = series.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0 或数据不足，无法进行 Z-score 标准化")
    z = (series - series.mean()) / std
    result = df.copy()
    result[f"{column}_zscore"] = z.round(4)
    result[f"{column}_zscore_outlier"] = z.abs() > threshold
    return result


# ---------------------------------------------------------------- 格式化

def load_mapping_table(file_path):
    """读取映射表（首行为表头，第一列原值、第二列新值）。"""
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == ".csv":
            table = pd.read_csv(file_path, header=0, dtype=str, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(file_path, header=0, dtype=str)
        else:
            raise ValueError("映射文件仅支持 csv、xlsx、xls 格式")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"映射文件读取失败：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）")
    mapping = {}
    for old, new in table.iloc[:, :2].itertuples(index=False):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射规则")
    return mapping


def replace_enum_values(df, column, mapping):
    """枚举值替换：根据映射表替换字段中的值。"""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v), v))
    return result


def format_numeric(df, column, decimal_places=2, mode="decimal"):
    """数值格式化：小数位数（decimal）、百分比（percent）、科学计数法（scientific）。"""
    _check_numeric(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not 0 <= int(decimal_places) <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间")
    places = int(decimal_places)
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(places)
    elif mode == "percent":
        result[column] = series.map(
            lambda x: x if pd.isna(x) else f"{x * 100:.{places}f}%")
    else:
        result[column] = series.map(
            lambda x: x if pd.isna(x) else f"{x:.{places}e}")
    return result


def standardize_dates(df, column, date_format="ISO"):
    """日期标准化：ISO 8601（YYYY-MM-DD）或自定义 strftime 格式。无法解析的值保持原样。"""
    _check_column(df, column)
    fmt = "%Y-%m-%d" if str(date_format).upper() == "ISO" else str(date_format)
    try:
        datetime(2000, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{fmt}") from exc
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df, column, mode="strip"):
    """字符串处理：大小写转换、去空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    functions = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "strip": lambda t: t.strip(),
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "filter_special": lambda t: _SPECIAL_CHAR_PATTERN.sub("", t),
    }
    fn = functions[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else fn(str(v)))
    return result


def apply_formatting_rules(df, rules):
    """依次应用已配置的格式规则，字段不存在的规则将被跳过。"""
    result = df.copy()
    for rule in rules:
        column = rule.get("column")
        if column not in result.columns:
            continue
        kind = rule.get("type")
        if kind == "enum":
            result = replace_enum_values(result, column, rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(result, column,
                                    rule.get("decimal_places", 2),
                                    rule.get("mode", "decimal"))
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("date_format", "ISO"))
        elif kind == "string":
            result = process_strings(result, column, rule.get("mode", "strip"))
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return result


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_column, value_column, connector=", ", prefix="", suffix=""):
    """行转列（聚合）：相同聚合键的记录合并为一行，值以连接符拼接。"""
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同")
    sub = df[[key_column, value_column]].dropna(subset=[key_column])

    def join_values(series):
        parts = [f"{prefix}{v}{suffix}" for v in series.dropna()]
        return connector.join(parts)

    grouped = sub.groupby(key_column, sort=False)[value_column].agg(join_values)
    return grouped.reset_index()


def detect_delimiter(series):
    """自动识别常见分隔符（逗号、分号、空格、Tab）。"""
    sample = "".join(series.dropna().astype(str).head(200))
    counts = {symbol: sample.count(symbol) for symbol in SUPPORTED_DELIMITER_SYMBOLS}
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        raise ValueError("无法自动识别分隔符，请手动指定分隔符")
    return best


def split_items(text, delimiter):
    """按分隔符拆分文本并去除空项。"""
    parts = text.split() if delimiter == " " else text.split(delimiter)
    return [p.strip() for p in parts if p.strip() != ""]


def apply_text_marking(item, quote_mode, delimiter):
    """文本标记：none / double / single / double_if_needed。"""
    if quote_mode == "none":
        return item
    if quote_mode == "double":
        return '"' + item.replace('"', '""') + '"'
    if quote_mode == "single":
        return "'" + item.replace("'", "''") + "'"
    needs_quote = delimiter in item or '"' in item or "\n" in item
    if needs_quote:
        return '"' + item.replace('"', '""') + '"'
    return item


def column_to_row(df, column, delimiter="auto", prefix="", suffix="", quote_mode="none"):
    """列转行（逐行拆分）：按分隔符将单元格拆分为多行，其他字段随之复制。"""
    _check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    if delimiter == "auto":
        delimiter = detect_delimiter(df[column])
    elif delimiter not in SUPPORTED_DELIMITER_SYMBOLS:
        raise ValueError("不支持的分隔符")
    columns = list(df.columns)
    position = columns.index(column)
    rows = []
    for values in df.itertuples(index=False, name=None):
        cell = values[position]
        if pd.isna(cell):
            rows.append(list(values))
            continue
        items = split_items(str(cell), delimiter)
        if not items:
            rows.append(list(values))
            continue
        for item in items:
            row = list(values)
            row[position] = f"{prefix}{apply_text_marking(item, quote_mode, delimiter)}{suffix}"
            rows.append(row)
    return pd.DataFrame(rows, columns=columns)
