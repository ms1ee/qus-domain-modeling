"""数据格式操作与清洗：枚举替换、数值/日期/字符串格式化、行列转换、缺失值处理。"""
import json
import os
import re
import warnings
from datetime import datetime as _datetime

import pandas as pd

DELIMITER_NAMES = {",": "逗号", ";": "分号", " ": "空格", "\t": "Tab"}
DELIMITER_CANDIDATES = [",", ";", " ", "\t"]
QUOTE_MODES = ("none", "all", "nonnumeric", "minimal")
FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")

_SPECIAL_RE = re.compile(r"[^\w\u4e00-\u9fff\s]")
_SPACE_RE = re.compile(r"\s+")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _check_numeric(df, column):
    _check_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段，无法执行该操作。")


# ---------------------------------------------------------------- 缺失值

def missing_statistics(df):
    """返回 (按字段统计表, 按记录统计表)。"""
    by_field = pd.DataFrame({
        "缺失数量": df.isna().sum(),
        "缺失比例": df.isna().mean(),
    })
    by_field.index.name = "字段名"
    per_row = df.isna().sum(axis=1)
    counts = per_row.value_counts().sort_index()
    by_record = pd.DataFrame({"记录数": counts})
    by_record["占比"] = by_record["记录数"] / len(df) if len(df) > 0 else 0.0
    by_record.index.name = "缺失字段数"
    return by_field, by_record


def drop_missing(df, columns=None, how="any"):
    """删除缺失值记录；columns 为 None 时检查全部字段。"""
    if columns:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """使用指定方法填充某字段缺失值，返回填充后的 DataFrame 副本。

    method 可选: mean, median, mode, zero, ffill, bfill, 或 "constant:值" 自定义常量。
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    if method == "mean":
        _check_numeric(df, column)
        series = series.fillna(series.mean())
    elif method == "median":
        _check_numeric(df, column)
        series = series.fillna(series.median())
    elif method == "mode":
        modes = series.mode()
        if not modes.empty:
            series = series.fillna(modes.iloc[0])
    elif method == "zero":
        _check_numeric(df, column)
        series = series.fillna(0)
    elif method == "ffill":
        series = series.ffill()
    elif method == "bfill":
        series = series.bfill()
    elif isinstance(method, str) and method.startswith("constant:"):
        value = method[len("constant:"):]
        series = series.fillna(value)
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    result[column] = series
    return result


# ---------------------------------------------------------------- 行列转换

def row_to_column(df, key_column, value_column, connector=", ", prefix="", suffix=""):
    """按聚合键分组，将值字段用连接符合并为一行。"""
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    work = df[[key_column, value_column]].dropna(subset=[key_column])

    def _join(values):
        items = [f"{prefix}{v}{suffix}" for v in values.dropna()]
        return connector.join(items)

    merged = work.groupby(key_column, sort=False)[value_column].apply(_join)
    result = merged.reset_index()
    result.columns = [key_column, f"{value_column}_合并"]
    return result


def _is_number(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def apply_quote(text, mode):
    """按文本标记模式对文本加双引号。"""
    if mode == "none":
        return text
    if mode == "all":
        need_quote = True
    elif mode == "nonnumeric":
        need_quote = not _is_number(text)
    elif mode == "minimal":
        need_quote = any(ch in text for ch in ['"', ",", ";", "\t", "\n"]) or " " in text
    else:
        raise ValueError(f"不支持的文本标记模式：{mode}")
    if not need_quote:
        return text
    return '"' + text.replace('"', '""') + '"'


def detect_delimiter(series):
    """自动识别分隔符（逗号/分号/空格/Tab），无法识别时返回 None。"""
    text = "\n".join(series.dropna().astype(str).head(200))
    counts = {ch: text.count(ch) for ch in DELIMITER_CANDIDATES}
    best = max(counts, key=lambda k: counts[k])
    if counts[best] == 0:
        return None
    return best


def column_to_row(df, column, delimiter, quote_mode="none", prefix="", suffix=""):
    """按分隔符将单元格拆分，每个元素展开为独立行。"""
    _check_column(df, column)
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{quote_mode}")

    def _explode(value):
        if pd.isna(value):
            return []
        parts = [p.strip() for p in str(value).split(delimiter)]
        return [apply_quote(f"{prefix}{p}{suffix}", quote_mode) for p in parts if p]

    out = df.copy()
    out[column] = pd.Series([_explode(v) for v in df[column]], index=df.index, dtype=object)
    out = out.explode(column).dropna(subset=[column]).reset_index(drop=True)
    return out


# ---------------------------------------------------------------- 格式化

def load_mapping(path):
    """读取枚举映射表：JSON对象，或 CSV/Excel 前两列（原值、新值）。"""
    if not os.path.isfile(path):
        raise ValueError("映射表文件不存在。")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("JSON映射表必须是键值对象。")
        return {str(k): v for k, v in data.items()}
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .json/.csv/.xlsx 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old)] = new
    if not mapping:
        raise ValueError("映射表内容为空。")
    return mapping


def format_enum(df, column, mapping):
    """枚举值替换，mapping 为 {原值: 新值}。"""
    _check_column(df, column)
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value), value)

    result[column] = result[column].map(_replace)
    return result


def format_numeric(df, column, decimals=2, mode="decimal"):
    """数值格式化：小数位、百分比、科学计数法。"""
    _check_column(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式模式：{mode}")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")
    result = df.copy()
    raw = result[column]
    numeric = pd.to_numeric(raw, errors="coerce")
    if (numeric.isna() & raw.notna()).any():
        raise ValueError(f"字段 {column} 中存在无法转换为数值的内容。")
    if mode == "decimal":
        result[column] = numeric.round(decimals)
    elif mode == "percent":
        result[column] = numeric.map(lambda v: None if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = numeric.map(lambda v: None if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def format_date(df, column, fmt="iso"):
    """日期标准化：fmt 为 'iso' (ISO 8601 YYYY-MM-DD) 或自定义 strftime 格式。"""
    _check_column(df, column)
    pattern = "%Y-%m-%d" if fmt == "iso" else fmt
    try:
        _datetime(2000, 1, 1).strftime(pattern)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{fmt}") from exc
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    result[column] = parsed.dt.strftime(pattern)
    return result


def process_string(df, column, mode):
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")
    funcs = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "trim": lambda s: _SPACE_RE.sub(" ", s).strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: _SPECIAL_RE.sub("", s),
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_format_rules(df, rules):
    """按格式化规则批量处理数据。

    rules 结构：
      {"enum": {列: 映射字典}, "numeric": {列: {"decimals": int, "mode": str}},
       "date": {列: 格式字符串}, "string": {列: 处理模式}}
    无法应用的规则会被跳过。
    """
    result = df.copy()
    for col, mapping in (rules.get("enum") or {}).items():
        if col in result.columns:
            result = format_enum(result, col, mapping)
    for col, cfg in (rules.get("numeric") or {}).items():
        if col in result.columns:
            try:
                result = format_numeric(result, col, cfg.get("decimals", 2), cfg.get("mode", "decimal"))
            except ValueError:
                continue
    for col, fmt in (rules.get("date") or {}).items():
        if col in result.columns:
            try:
                result = format_date(result, col, fmt)
            except ValueError:
                continue
    for col, mode in (rules.get("string") or {}).items():
        if col in result.columns:
            result = process_string(result, col, mode)
    return result
