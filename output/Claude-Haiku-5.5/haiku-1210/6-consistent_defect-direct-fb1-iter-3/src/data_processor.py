"""数据格式操作（行列转换、格式化、字符串处理）与缺失值处理。"""

import re

import numpy as np
import pandas as pd

QUOTE_MODES = ("none", "single", "double")
NUMBER_MODES = ("fixed", "percent", "scientific")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}  # ISO 8601
STRING_MODES = ("upper", "lower", "title", "strip", "filter")


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _is_numeric_field(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _require_numeric(df, column):
    _require_column(df, column)
    if not _is_numeric_field(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段。")


def _text(value):
    return "" if pd.isna(value) else str(value)


def _quote(text, quote_mode):
    if quote_mode == "none":
        return text
    if quote_mode == "single":
        return f"'{text}'"
    if quote_mode == "double":
        return f'"{text}"'
    raise ValueError("不支持的文本标记方式。")


# ---------------------------------------------------------------- 行列转换

def rows_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """行转列（聚合）：按关键字段分组，将值字段合并为一个字符串。

    每个元素为 prefix + 值 + suffix，元素之间的分隔符为 delimiter + connector。
    返回包含关键字段与合并结果字段的 DataFrame。
    """
    _require_column(df, key_column)
    _require_column(df, value_column)
    if delimiter == "":
        raise ValueError("分隔符不能为空。")
    separator = delimiter + connector

    def aggregate(values):
        return separator.join(f"{prefix}{_text(v)}{suffix}" for v in values)

    grouped = df.groupby(key_column, sort=False, dropna=False)[value_column].apply(aggregate)
    return grouped.reset_index()


def columns_to_rows(df, columns, connector="", prefix="", suffix="", quote_mode="none",
                    output_column="合并结果"):
    """列转行（逐行模式）：每条记录的所选字段合并为一行文本，分隔符固定为逗号。

    元素之间的分隔符为 "," + connector；quote_mode 为 none/single/double。
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for col in columns:
        _require_column(df, col)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("不支持的文本标记方式。")
    separator = "," + connector
    texts = []
    for _, row in df[list(columns)].iterrows():
        parts = [_quote(f"{prefix}{_text(row[col])}{suffix}", quote_mode) for col in columns]
        texts.append(separator.join(parts))
    return pd.DataFrame({output_column: texts})


# ---------------------------------------------------------------- 格式化

def parse_mapping(text):
    """解析用户输入的枚举映射，格式为 键=值，多组之间用分号或逗号分隔。"""
    mapping = {}
    for item in re.split(r"[;,，；]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射格式错误：“{item}”，应为 键=值。")
        key, value = item.split("=", 1)
        key = key.strip()
        if key == "":
            raise ValueError(f"映射格式错误：“{item}”缺少键。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则不能为空。")
    return mapping


def replace_enum(df, column, mapping):
    """枚举值替换：按映射替换字段中的取值，未匹配的值保持不变。"""
    _require_column(df, column)
    out = df.copy()
    out[column] = out[column].apply(lambda v: mapping.get(_text(v), v) if pd.notna(v) else v)
    return out


def format_numeric(df, column, decimals=2, mode="fixed"):
    """数值格式化：fixed 保留小数；percent 输出百分比文本；scientific 输出科学计数法文本。"""
    _require_numeric(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError("不支持的数值格式化模式。")
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    out = df.copy()
    if mode == "fixed":
        out[column] = out[column].round(decimals)
        return out

    def fmt(value):
        if pd.isna(value):
            return value
        if mode == "percent":
            return f"{value * 100:.{decimals}f}%"
        return f"{value:.{decimals}e}"

    out[column] = out[column].apply(fmt)
    return out


def standardize_dates(df, column, date_format="date"):
    """日期标准化为 ISO 8601；无法解析的值保持原样。"""
    _require_column(df, column)
    if date_format not in DATE_FORMATS:
        raise ValueError("不支持的日期格式。")
    with pd.option_context("mode.chained_assignment", None):
        parsed = pd.to_datetime(df[column], errors="coerce")
    out = df.copy()
    out[column] = out[column].astype(object)
    mask = parsed.notna()
    out.loc[mask, column] = parsed[mask].dt.strftime(DATE_FORMATS[date_format])
    return out


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去除空白、过滤特殊字符。"""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理模式。")
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "strip": lambda s: re.sub(r"\s+", "", s),
        "filter": lambda s: re.sub(r"[^\w\s]", "", s),
    }
    out = df.copy()
    func = funcs[mode]
    out[column] = out[column].apply(lambda v: func(str(v)) if pd.notna(v) else v)
    return out


# ---------------------------------------------------------------- 缺失值

def missing_summary_by_record(df):
    """按记录维度统计缺失情况。"""
    total = len(df)
    rows_with_missing = int(df.isna().any(axis=1).sum())
    return {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "含缺失值记录占比": f"{rows_with_missing / total * 100:.2f}%" if total else "0.00%",
        "缺失单元格总数": int(df.isna().sum().sum()),
    }


def drop_missing_rows(df, columns=None):
    """删除含缺失值的记录，可指定判定字段。"""
    return df.dropna(subset=columns).copy()


def handle_missing_values_fill(df, column, method):
    """对数值型字段进行缺失值填充，返回填充后的 DataFrame（副本）。

    填充仅作用于数值型字段；对非数值型字段不做任何修改，返回原数据的副本。

    method 取值（忽略大小写与首尾空白）：
      "mean"          使用均值填充
      "median"        使用中位数填充
      "mode"          使用众数填充
      "custom:<数值>" 使用自定义数值填充，例如 "custom:0"
    """
    _require_column(df, column)
    out = df.copy()
    if not _is_numeric_field(out[column]):
        return out
    if not isinstance(method, str):
        raise ValueError("填充方式必须为字符串。")
    key = method.strip()
    lowered = key.lower()
    series = out[column]
    if lowered == "mean":
        value = series.mean()
    elif lowered == "median":
        value = series.median()
    elif lowered == "mode":
        modes = series.mode()
        value = modes.iloc[0] if not modes.empty else np.nan
    elif lowered.startswith("custom:"):
        try:
            value = float(key[len("custom:"):].strip())
        except ValueError:
            raise ValueError("自定义填充值必须为数值。")
    else:
        raise ValueError("不支持的填充方式，可选：mean、median、mode、custom:<数值>。")
    if pd.isna(value):
        raise ValueError("该字段没有可用于计算的非缺失值。")
    out[column] = series.fillna(value)
    return out


# ---------------------------------------------------------------- 导出格式规则

def describe_rule(rule):
    kind, col = rule["kind"], rule["column"]
    if kind == "enum":
        return f"枚举替换 [{col}]: {rule['mapping']}"
    if kind == "number":
        return f"数值格式化 [{col}]: 小数位={rule['decimals']}, 模式={rule['mode']}"
    if kind == "date":
        return f"日期标准化 [{col}]: {rule['date_format']}"
    if kind == "string":
        return f"字符串处理 [{col}]: {rule['mode']}"
    return f"未知规则 [{col}]"


def apply_format_rules(df, rules):
    """依次应用格式规则列表。规则字段不存在时跳过。"""
    out = df
    for rule in rules:
        col = rule["column"]
        if col not in out.columns:
            continue
        kind = rule["kind"]
        if kind == "enum":
            out = replace_enum(out, col, rule["mapping"])
        elif kind == "number":
            out = format_numeric(out, col, rule["decimals"], rule["mode"])
        elif kind == "date":
            out = standardize_dates(out, col, rule["date_format"])
        elif kind == "string":
            out = process_strings(out, col, rule["mode"])
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return out
