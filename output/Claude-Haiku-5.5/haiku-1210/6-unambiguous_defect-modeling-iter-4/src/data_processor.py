"""数据预处理模块：字段类型识别、缺失值处理、行列转换与数据格式化。"""

import os
import re
import warnings
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

NUMERIC = "numerical"
CATEGORICAL = "categorical"
DATE = "date"

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
DELIMITER_CANDIDATES = (",", ";", " ", "\t")
QUOTE_MODES = ("none", "double", "single", "minimal")
NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
ISO_DATE_FORMAT = "%Y-%m-%d"


def _check_columns(df, columns):
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在: {col}")


def _parse_dates(series):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(series, errors="coerce")


# ---------------------------------------------------------------------------
# 字段类型识别与元数据
# ---------------------------------------------------------------------------

def classify_column(series):
    """识别字段类型：numerical / categorical / date。"""
    s = series.dropna()
    if s.empty:
        return CATEGORICAL
    if pd.api.types.is_bool_dtype(s):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(s):
        return NUMERIC
    if pd.api.types.is_datetime64_any_dtype(s):
        return DATE
    try:
        pd.to_numeric(s, errors="raise")
        return NUMERIC
    except (ValueError, TypeError):
        pass
    try:
        parsed = _parse_dates(s.astype(str))
        if parsed.notna().mean() >= 0.9:
            return DATE
    except (ValueError, TypeError, OverflowError):
        pass
    return CATEGORICAL


def describe_fields(df):
    """返回字段元数据表：field, data_type, missing_ratio。"""
    rows = []
    total = len(df)
    for col in df.columns:
        s = df[col]
        missing = float(s.isna().mean()) if total else 0.0
        rows.append({
            "field": str(col),
            "data_type": classify_column(s),
            "missing_ratio": missing,
        })
    return pd.DataFrame(rows, columns=["field", "data_type", "missing_ratio"])


# ---------------------------------------------------------------------------
# 缺失值统计与处理
# ---------------------------------------------------------------------------

def missing_summary_by_field(df):
    """按字段统计缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        cnt = int(df[col].isna().sum())
        rows.append({
            "field": str(col),
            "missing_count": cnt,
            "missing_ratio": cnt / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["field", "missing_count", "missing_ratio"])


def missing_summary_by_record(df):
    """按记录统计缺失字段数量与缺失比例。"""
    counts = df.isna().sum(axis=1).astype(int)
    ncol = df.shape[1]
    return pd.DataFrame({
        "record_index": df.index,
        "missing_count": counts.values,
        "missing_ratio": counts.values / ncol if ncol else 0.0,
    })


def drop_missing_rows(df, columns=None):
    """删除缺失值记录。columns 为 None 时检查所有字段。"""
    if columns is None:
        return df.dropna().reset_index(drop=True)
    columns = list(columns)
    _check_columns(df, columns)
    return df.dropna(subset=columns).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段缺失值，返回新的 DataFrame。

    method 取值: mean, median, mode, ffill, bfill, zero
    """
    _check_columns(df, [column])
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法: {method}")
    out = df.copy()
    s = out[column]
    if method in ("mean", "median"):
        numeric = pd.to_numeric(s, errors="coerce").dropna()
        if numeric.empty:
            raise ValueError("该字段没有可计算的数值，无法使用均值/中位数填充。")
        value = numeric.mean() if method == "mean" else numeric.median()
        out[column] = s.fillna(value)
    elif method == "mode":
        modes = s.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        out[column] = s.fillna(modes.iloc[0])
    elif method == "ffill":
        out[column] = s.ffill()
    elif method == "bfill":
        out[column] = s.bfill()
    else:
        out[column] = s.fillna(0)
    return out


def fill_missing_constant(df, column, value):
    """使用用户指定的常量填充缺失值。"""
    _check_columns(df, [column])
    out = df.copy()
    out[column] = out[column].fillna(value)
    return out


# ---------------------------------------------------------------------------
# 行列转换
# ---------------------------------------------------------------------------

DELIMITER_NAMES = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}


def detect_delimiter(series):
    """自动识别字段中最常用的分隔符（逗号/分号/空格/制表符），无法识别返回 None。"""
    counts = {d: 0 for d in DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for d in counts:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def row_to_column(df, key_column, value_column, connector=",", prefix="", suffix=""):
    """行转列（聚合）：按关键字段分组，将值字段用连接符合并为一个单元格。"""
    _check_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同。")

    def _join(values):
        items = [str(v) for v in values if not pd.isna(v)]
        return f"{prefix}{connector.join(items)}{suffix}"

    grouped = df.groupby(key_column, sort=False, dropna=False)[value_column].agg(_join)
    return grouped.rename(value_column).reset_index()


def _apply_quote(text, mode):
    if mode == "none":
        return text
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    needs = any(ch in text for ch in ('"', ",", ";", " ", "\t", "\n"))
    if needs:
        return '"' + text.replace('"', '""') + '"'
    return text


def column_to_row(df, column, delimiter=None, prefix="", suffix="", quote_mode="none"):
    """列转行：按分隔符拆分字段值，每个拆分项生成一条记录。

    delimiter 为 None 时自动识别（逗号/分号/空格/制表符）；为 "" 时不拆分。
    """
    _check_columns(df, [column])
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式: {quote_mode}")
    if delimiter is None:
        delimiter = detect_delimiter(df[column]) or ""
    columns = list(df.columns)
    records = []
    for _, row in df.iterrows():
        raw = row[column]
        if pd.isna(raw):
            pieces = [""]
        else:
            text = str(raw)
            if delimiter:
                pieces = [p.strip() for p in text.split(delimiter) if p.strip()] or [""]
            else:
                pieces = [text.strip()]
        for piece in pieces:
            rec = {c: row[c] for c in columns}
            rec[column] = f"{prefix}{_apply_quote(piece, quote_mode)}{suffix}"
            records.append(rec)
    return pd.DataFrame(records, columns=columns)


# ---------------------------------------------------------------------------
# 数据格式化
# ---------------------------------------------------------------------------

def load_mapping_file(path):
    """读取映射表（CSV/Excel），首行为表头，首列为原值，次列为新值。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str, keep_default_na=False)
    else:
        raise ValueError("映射表仅支持 .csv、.xlsx、.xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        k = str(key).strip()
        if k:
            mapping[k] = str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效条目。")
    return mapping


def replace_enum_values(df, column, mapping):
    """枚举值替换：未在映射表中的值保持不变。"""
    _check_columns(df, [column])
    out = df.copy()
    str_map = {str(k): v for k, v in mapping.items()}

    def _replace(v):
        if pd.isna(v):
            return v
        if v in mapping:
            return mapping[v]
        return str_map.get(str(v), v)

    out[column] = out[column].map(_replace)
    return out


def format_numeric(df, column, mode="decimal", decimal_places=2):
    """数值格式化：小数位、百分比、科学计数法。"""
    _check_columns(df, [column])
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError(f"不支持的数值格式模式: {mode}")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    out = df.copy()
    values = pd.to_numeric(out[column], errors="coerce")
    if mode == "decimal":
        out[column] = values.round(decimal_places)
    elif mode == "percent":
        out[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
        )
    else:
        out[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimal_places}e}"
        )
    return out


def standardize_dates(df, column, date_format="ISO"):
    """日期标准化：ISO 8601（YYYY-MM-DD）或自定义 strftime 格式。无法解析的值保持原样。"""
    _check_columns(df, [column])
    fmt = ISO_DATE_FORMAT if str(date_format).upper() in ("ISO", "ISO8601", "ISO 8601") else date_format
    out = df.copy()
    parsed = _parse_dates(out[column])
    formatted = parsed.dt.strftime(fmt)
    out[column] = formatted.where(parsed.notna(), out[column])
    return out


def process_strings(df, column, mode="trim"):
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式: {mode}")
    funcs = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "trim": lambda t: re.sub(r"\s+", " ", t).strip(),
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "filter_special": lambda t: re.sub(r"[^\w\s\u4e00-\u9fff]", "", t),
    }
    func = funcs[mode]
    out = df.copy()
    out[column] = out[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return out


@dataclass
class FormattingRule:
    """格式化规则：可用于导出前批量应用。"""
    column: object
    format_type: str  # enum / numeric / date / string
    decimal_places: int = 2
    numeric_mode: str = "decimal"
    date_format: str = "ISO"
    string_mode: str = "trim"
    mapping: Optional[Dict[str, str]] = None

    def describe(self):
        if self.format_type == "enum":
            detail = f"枚举替换，映射 {len(self.mapping or {})} 条"
        elif self.format_type == "numeric":
            detail = f"数值格式化，模式={self.numeric_mode}，小数位={self.decimal_places}"
        elif self.format_type == "date":
            detail = f"日期标准化，格式={self.date_format}"
        else:
            detail = f"字符串处理，模式={self.string_mode}"
        return f"字段 [{self.column}] - {detail}"


def apply_formatting_rules(df, rules):
    """依次应用格式化规则，返回新的 DataFrame。"""
    out = df.copy()
    for rule in rules:
        if rule.column not in out.columns:
            continue
        if rule.format_type == "enum":
            out = replace_enum_values(out, rule.column, rule.mapping or {})
        elif rule.format_type == "numeric":
            out = format_numeric(out, rule.column, rule.numeric_mode, rule.decimal_places)
        elif rule.format_type == "date":
            out = standardize_dates(out, rule.column, rule.date_format)
        elif rule.format_type == "string":
            out = process_strings(out, rule.column, rule.string_mode)
        else:
            raise ValueError(f"未知的格式化规则类型: {rule.format_type}")
    return out
