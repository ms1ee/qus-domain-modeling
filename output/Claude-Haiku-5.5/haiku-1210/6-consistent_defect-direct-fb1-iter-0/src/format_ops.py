"""数据格式操作模块：行列转换、枚举值替换、数值/日期/字符串格式化及格式规则应用。"""

import re
import warnings

import numpy as np
import pandas as pd

from src.analysis import ensure_column, ensure_numeric

DELIMITERS = {"comma": ",", "semicolon": ";", "pipe": "|", "space": " ", "tab": "\t"}
TEXT_MARKS = {"none": "", "single": "'", "double": '"'}
COMMA = ","
NUMERIC_STYLES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
OP_LABELS = {"mapping": "枚举值替换", "numeric": "数值格式化", "date": "日期标准化", "string": "字符串处理"}


def _text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ---------------- 行列转换 ----------------

def row_to_column(df, key_column, value_column, delimiter=",", connector=":", prefix="", suffix=""):
    """行转列（聚合）：按聚合键分组，将每组的值以 delimiter 拼接为一个单元格。

    输出单列 "{value_column}_合并"，每行格式为：键 + connector + 拼接后的值。
    每个值先加上 prefix 与 suffix。
    """
    ensure_column(df, key_column)
    ensure_column(df, value_column)
    work = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    lines = []
    for key, group in work.groupby(key_column, sort=False):
        tokens = [f"{prefix}{_text(v)}{suffix}" for v in group[value_column]]
        lines.append(f"{_text(key)}{connector}{delimiter.join(tokens)}")
    return pd.DataFrame({f"{value_column}_合并": lines})


def column_to_row(df, columns, connector=None, prefix="", suffix="", text_mark="none"):
    """列转行（逐行模式）：每条记录生成一行文本，各字段之间固定使用逗号分隔。

    connector 不为 None 时，每个字段输出为“字段名 + connector + 值”。
    text_mark 为 none / single（单引号）/ double（双引号）。
    """
    for col in columns:
        ensure_column(df, col)
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式仅支持 none、single、double。")
    mark = TEXT_MARKS[text_mark]
    lines = []
    for record in df[list(columns)].itertuples(index=False):
        tokens = []
        for col, value in zip(columns, record):
            text = "" if pd.isna(value) else _text(value)
            body = f"{mark}{prefix}{text}{suffix}{mark}"
            tokens.append(body if connector is None else f"{col}{connector}{body}")
        lines.append(COMMA.join(tokens))
    return pd.DataFrame({"行转换结果": lines})


# ---------------- 枚举值替换 ----------------

def parse_mapping_text(text: str) -> dict:
    """解析用户输入的映射关系，格式：原值=新值，多组用逗号分隔。"""
    mapping = {}
    for part in re.split(r"[,，;；]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误：“{part}”，应为 原值=新值。")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射格式错误：“{part}”的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则不能为空。")
    return mapping


def replace_enum(df, column, mapping):
    """按映射表替换字段中的枚举值，返回新 DataFrame。"""
    ensure_column(df, column)
    out = df.copy()
    out[column] = [mapping.get(_text(v), v) if not pd.isna(v) else v for v in out[column]]
    return out


# ---------------- 数值格式化 ----------------

def format_numeric(df, column, decimals=2, style="fixed"):
    """数值格式化。style: fixed（定点小数）/ percent（百分比字符串）/ scientific（科学计数法字符串）。"""
    ensure_numeric(df, column)
    if style not in NUMERIC_STYLES:
        raise ValueError("数值格式仅支持 fixed、percent、scientific。")
    decimals = int(decimals)
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    values = pd.to_numeric(df[column], errors="coerce")

    def _fmt(v):
        if pd.isna(v):
            return np.nan
        if style == "percent":
            return f"{v * 100:.{decimals}f}%"
        if style == "scientific":
            return f"{v:.{decimals}e}"
        return round(float(v), decimals)

    out = df.copy()
    out[column] = [_fmt(v) for v in values]
    return out


# ---------------- 日期标准化 ----------------

def standardize_dates(df, column, with_time=False):
    """将日期字段统一为 ISO 8601 格式（YYYY-MM-DD，或 with_time 时为 YYYY-MM-DDTHH:MM:SS）。

    无法识别的记录保留原值。返回 (新DataFrame, 无法识别的记录数)。
    """
    ensure_column(df, column)
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    fmt = "%Y-%m-%dT%H:%M:%S" if with_time else "%Y-%m-%d"
    formatted = [p.strftime(fmt) if pd.notna(p) else None for p in parsed]
    invalid = original.notna() & pd.Series([pd.isna(p) for p in parsed], index=original.index)
    out = df.copy()
    out[column] = [f if f is not None else o for f, o in zip(formatted, original)]
    return out, int(invalid.sum())


# ---------------- 字符串处理 ----------------

def process_strings(df, column, mode):
    """字符串处理。mode: upper/lower/title/trim（去首尾并压缩空格）/remove_spaces/remove_special。"""
    ensure_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式不支持。")

    def _fn(v):
        if pd.isna(v):
            return v
        s = str(v)
        if mode == "upper":
            return s.upper()
        if mode == "lower":
            return s.lower()
        if mode == "title":
            return s.title()
        if mode == "trim":
            return re.sub(r"\s+", " ", s.strip())
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", s)
        return re.sub(r"[^\w\u4e00-\u9fff]", "", s)

    out = df.copy()
    out[column] = out[column].map(_fn)
    return out


# ---------------- 格式规则 ----------------

def describe_rule(rule) -> str:
    """生成格式规则的可读描述。"""
    return f"{OP_LABELS.get(rule['op'], rule['op'])} -> 字段 {rule['column']}，参数 {rule.get('params', {})}"


def apply_rules(df, rules):
    """依次应用已保存的格式规则，返回新 DataFrame。字段不存在的规则将被跳过。"""
    out = df.copy()
    for rule in rules or []:
        col = rule["column"]
        if col not in out.columns:
            continue
        op = rule["op"]
        params = rule.get("params", {})
        if op == "mapping":
            out = replace_enum(out, col, params["mapping"])
        elif op == "numeric":
            out = format_numeric(out, col, **params)
        elif op == "date":
            out, _ = standardize_dates(out, col, params.get("with_time", False))
        elif op == "string":
            out = process_strings(out, col, params["mode"])
    return out
