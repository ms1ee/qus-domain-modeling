"""数据格式化模块：枚举替换、数值格式化、日期标准化、字符串处理。"""
import datetime
import os
import re
import warnings

import pandas as pd

from src.data_processor._utils import ensure_columns, ensure_numeric_columns

NUMERIC_MODES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]")


def load_mapping_file(path):
    """读取枚举映射文件（第一列为原值，第二列为新值），返回字典。"""
    text = str(path).strip().strip('"').strip("'")
    if not os.path.isfile(text):
        raise FileNotFoundError(f"映射文件不存在：{text}")
    ext = os.path.splitext(text)[1].lower()
    if ext == ".csv":
        try:
            table = pd.read_csv(text, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(text, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(text, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .csv、.xlsx、.xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（第一列原值，第二列新值）。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def replace_enum(df, column, mapping, keep_unmapped=True):
    """枚举值替换。mapping 为 {原值: 新值}；未映射的值按 keep_unmapped 保留或置空。"""
    ensure_columns(df, [column])
    if not mapping:
        raise ValueError("映射表为空。")
    normalized = {str(k).strip(): v for k, v in mapping.items()}
    out = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        key = str(value).strip()
        if key in normalized:
            return normalized[key]
        return value if keep_unmapped else None

    out[column] = out[column].map(_replace)
    return out


def format_numeric(df, columns, decimals=2, mode="fixed"):
    """数值格式化。

    mode: fixed（保留小数位）、percent（百分比字符串）、scientific（科学计数法字符串）。
    """
    cols = ensure_numeric_columns(df, columns)
    if not isinstance(decimals, int) or isinstance(decimals, bool) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式仅支持 fixed、percent、scientific。")
    out = df.copy()
    for c in cols:
        series = out[c]
        if mode == "fixed":
            out[c] = series.round(decimals)
        elif mode == "percent":
            out[c] = series.map(lambda v: v if pd.isna(v) else f"{v * 100:.{decimals}f}%")
        else:
            out[c] = series.map(lambda v: v if pd.isna(v) else f"{v:.{decimals}e}")
    return out


def standardize_dates(df, columns, date_format="%Y-%m-%d"):
    """日期标准化：将字段统一转换为指定格式的字符串，无法解析的值保持原样。"""
    cols = ensure_columns(df, columns)
    try:
        datetime.datetime(2000, 1, 1).strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{date_format}") from exc
    out = df.copy()
    for c in cols:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(out[c], errors="coerce")
        formatted = parsed.dt.strftime(date_format)
        out[c] = formatted.where(parsed.notna(), out[c])
    return out


def process_strings(df, columns, mode):
    """字符串处理。

    mode: upper / lower / title / trim（去首尾空格）/
          remove_spaces（去除所有空白）/ remove_special（过滤特殊字符，保留字母、数字、中文）。
    """
    cols = ensure_columns(df, columns)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    funcs = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "trim": lambda t: t.strip(),
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "remove_special": lambda t: _SPECIAL_CHARS.sub("", t),
    }
    func = funcs[mode]
    out = df.copy()
    for c in cols:
        out[c] = out[c].map(lambda v: func(v) if isinstance(v, str) else v)
    return out


def apply_format_rules(df, rules):
    """按已配置的导出格式规则依次应用：枚举替换 -> 数值格式 -> 日期标准化 -> 字符串处理。"""
    out = df.copy()
    enum_rule = rules.get("enum")
    if enum_rule:
        out = replace_enum(out, enum_rule["column"], enum_rule["mapping"])
    numeric_rule = rules.get("numeric")
    if numeric_rule:
        out = format_numeric(out, numeric_rule["columns"],
                             numeric_rule["decimals"], numeric_rule["mode"])
    date_rule = rules.get("date")
    if date_rule:
        out = standardize_dates(out, date_rule["columns"], date_rule["format"])
    string_rule = rules.get("string")
    if string_rule:
        out = process_strings(out, string_rule["columns"], string_rule["mode"])
    return out
