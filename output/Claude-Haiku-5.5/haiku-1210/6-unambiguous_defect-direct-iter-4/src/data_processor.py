"""Data format operations, formatting rules, missing value handling and outlier handling."""
import os
import re
import warnings
from datetime import datetime

import numpy as np
import pandas as pd

import analysis

VALID_FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
QUOTE_MODES = ("none", "all", "nonnumeric", "minimal")
NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "remove_special")
_NUMERIC_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")


def _check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def _require_numeric(series, column):
    if not pd.api.types.is_numeric_dtype(series):
        raise ValueError(f"字段 {column} 不是数值类型，无法使用该操作。")


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column. method: mean, median, mode, ffill, bfill, zero."""
    _check_column(df, column)
    if method not in VALID_FILL_METHODS:
        raise ValueError(f"不支持的填充方法: {method}，可选: {', '.join(VALID_FILL_METHODS)}")
    result = df.copy()
    s = df[column]
    if method == "mean":
        _require_numeric(s, column)
        result[column] = s.fillna(s.mean())
    elif method == "median":
        _require_numeric(s, column)
        result[column] = s.fillna(s.median())
    elif method == "mode":
        m = s.mode(dropna=True)
        if m.empty:
            raise ValueError(f"字段 {column} 没有有效的众数，无法填充。")
        result[column] = s.fillna(m.iloc[0])
    elif method == "ffill":
        result[column] = s.ffill()
    elif method == "bfill":
        result[column] = s.bfill()
    elif method == "zero":
        _require_numeric(s, column)
        result[column] = s.fillna(0)
    return result


def fill_constant_value(df, column, value):
    """Fill missing values of a column with a user-given constant."""
    _check_column(df, column)
    result = df.copy()
    fill = value
    if pd.api.types.is_numeric_dtype(df[column]):
        try:
            fill = float(value)
        except ValueError as exc:
            raise ValueError("字段为数值类型，填充值必须为数字。") from exc
    result[column] = df[column].fillna(fill)
    return result


def delete_missing(df, how="any"):
    """Delete rows with missing values. how='any' drops rows with any missing; 'all' only fully-empty rows."""
    if how not in ("any", "all"):
        raise ValueError("删除方式仅支持 'any' 或 'all'。")
    return df.dropna(how=how).reset_index(drop=True)


def missing_summary(df):
    """Return (field_df, record_df) missing statistics by field and by record."""
    total = len(df)
    miss = df.isna()
    field_rows = []
    for col in df.columns:
        cnt = int(miss[col].sum())
        field_rows.append({
            "字段名": str(col),
            "缺失数": cnt,
            "缺失比例": (cnt / total) if total else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数", "缺失比例"])

    per_row = miss.sum(axis=1).values
    positions = np.where(per_row > 0)[0]
    record_rows = []
    for pos in positions:
        missing_cols = [str(c) for c, flag in zip(df.columns, miss.iloc[pos].values) if flag]
        record_rows.append({
            "行号(从1开始)": int(pos) + 1,
            "缺失字段数": int(per_row[pos]),
            "缺失字段": ", ".join(missing_cols),
        })
    record_df = pd.DataFrame(record_rows, columns=["行号(从1开始)", "缺失字段数", "缺失字段"])
    return field_df, record_df


# ---------------------------------------------------------------- outliers

def handle_outliers(df, column, action="mark", method="iqr", threshold=3.0):
    """Handle outliers. action: 'mark' (add flag column), 'cap' (clip to limits), 'nan' (set missing)."""
    _check_column(df, column)
    if action not in ("mark", "cap", "nan"):
        raise ValueError("异常值处理方式仅支持 'mark'、'cap' 或 'nan'。")
    result = df.copy()
    mask = analysis.outlier_mask(df, column, method=method, threshold=threshold)
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "cap":
        _require_numeric(df[column], column)
        lower, upper = analysis.outlier_limits(df, column, method=method, threshold=threshold)
        result[column] = df[column].clip(lower, upper)
    else:
        result.loc[mask, column] = np.nan
    return result


def zscore_column(df, column):
    """Add a Z-score normalized column named '<column>_Z分数'."""
    _check_column(df, column)
    result = df.copy()
    result[f"{column}_Z分数"] = analysis.zscore_normalize(df, column)
    return result


# ---------------------------------------------------------------- row/column transform

def detect_delimiter(series, sample_size=200):
    """Automatically recognize the most frequent delimiter among comma, semicolon, Tab and space."""
    candidates = [",", ";", "\t", " "]
    sample = series.dropna().astype(str).head(sample_size)
    best, best_count = ",", 0
    for d in candidates:
        count = int(sample.str.count(re.escape(d)).sum()) if len(sample) else 0
        if count > best_count:
            best, best_count = d, count
    return best


def _quote(text, mode):
    if mode == "none":
        return text
    if mode == "nonnumeric" and _NUMERIC_RE.match(text):
        return text
    if mode == "minimal" and not re.search(r'[,;\t\n"\s]', text):
        return text
    return '"' + text.replace('"', '""') + '"'


def row_to_column(df, key_col, value_col, mode="expand", connector=",", prefix="", suffix=""):
    """Row-to-column conversion.

    mode 'expand': one row per key, the values of value_col become columns value_col_1..n.
    mode 'join': one row per key, values joined by the connector into a single cell.
    """
    _check_column(df, key_col)
    _check_column(df, value_col)
    if mode not in ("expand", "join"):
        raise ValueError("行转列模式仅支持 'expand' 或 'join'。")
    work = df[[key_col, value_col]].copy()
    work = work[work[value_col].notna() & work[key_col].notna()].copy()
    work["__val"] = prefix + work[value_col].astype(str) + suffix
    if mode == "join":
        out = work.groupby(key_col, sort=False)["__val"].agg(lambda x: connector.join(x))
        out = out.reset_index().rename(columns={"__val": value_col})
        return out
    work["__seq"] = work.groupby(key_col, sort=False).cumcount() + 1
    wide = work.pivot(index=key_col, columns="__seq", values="__val")
    wide.columns = [f"{value_col}_{int(c)}" for c in wide.columns]
    return wide.reset_index()


def column_to_row(df, column, delimiter=None, prefix="", suffix="", quote="none", keep_other=True):
    """Column-to-row conversion: split a column by delimiter into separate rows.

    delimiter None means automatic recognition. Each item gets prefix/suffix and text marking
    (quote in none/all/nonnumeric/minimal modes).
    """
    _check_column(df, column)
    if quote not in QUOTE_MODES:
        raise ValueError(f"文本标记模式仅支持: {', '.join(QUOTE_MODES)}")
    delim = delimiter if delimiter else detect_delimiter(df[column])
    whitespace = delim in (" ", "\t")

    def split_cell(value):
        if pd.isna(value):
            return []
        text = str(value)
        parts = text.split() if whitespace else text.split(delim)
        items = []
        for p in parts:
            p = p.strip()
            if p:
                items.append(_quote(f"{prefix}{p}{suffix}", quote))
        return items

    work = df.copy()
    work["__items"] = df[column].map(split_cell)
    work = work.explode("__items")
    work = work[work["__items"].notna()].copy()
    work[column] = work["__items"]
    work = work.drop(columns="__items").reset_index(drop=True)
    if not keep_other:
        work = work[[column]]
    return work


# ---------------------------------------------------------------- formatting

def _norm_key(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _lookup(mapping, value):
    if pd.isna(value):
        return value
    key = _norm_key(value)
    if key in mapping:
        return mapping[key]
    return value


def load_mapping_file(path):
    """Load a two-column mapping file (original value, new value) from .xlsx/.xls/.csv."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path)
    elif ext == ".csv":
        try:
            table = pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, encoding="gbk")
    else:
        raise ValueError("映射文件仅支持 .xlsx/.xls/.csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    mapping = {}
    for k, v in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(k):
            continue
        mapping[_norm_key(k)] = v
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def map_values(df, column, mapping):
    """Replace enumerated values using the mapping dict; unmatched values are kept."""
    _check_column(df, column)
    if not isinstance(mapping, dict):
        raise TypeError("mapping 必须是字典类型。")
    result = df.copy()
    result[column] = df[column].map(lambda v: _lookup(mapping, v))
    return result


def format_numbers(df, column, decimals=2, mode="decimal"):
    """Numerical formatting: 'decimal' (rounding), 'percent' (x100 with %), 'scientific' notation."""
    _check_column(df, column)
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须是 0~10 之间的整数。")
    if mode not in NUMBER_MODES:
        raise ValueError(f"数值格式化模式仅支持: {', '.join(NUMBER_MODES)}")
    result = df.copy()
    s = pd.to_numeric(df[column], errors="coerce")
    if mode == "decimal":
        result[column] = s.round(decimals)
    elif mode == "percent":
        result[column] = s.map(lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else None)
    else:
        result[column] = s.map(lambda x: f"{x:.{decimals}e}" if pd.notna(x) else None)
    return result


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """Standardize date values to a strftime format (default ISO 8601 date). Unparseable values are kept."""
    _check_column(df, column)
    try:
        datetime(2000, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效: {fmt}") from exc
    s = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(s, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), s)
    return result


_STRING_FUNCS = {
    "upper": lambda t: t.upper(),
    "lower": lambda t: t.lower(),
    "title": lambda t: t.title(),
    "strip": lambda t: t.strip(),
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "remove_special": lambda t: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", t),
}


def string_process(df, column, mode):
    """String processing: upper/lower/title case, trim spaces, remove spaces, filter special characters."""
    _check_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError(f"字符串处理模式仅支持: {', '.join(STRING_MODES)}")
    fn = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: fn(v) if isinstance(v, str) else v)
    return result


def apply_format_rules(df, rules):
    """Apply configured formatting rules in order.

    Rule dicts: {"type": "map", "column", "mapping_file"}, {"type": "number", "column", "decimals", "mode"},
    {"type": "date", "column", "fmt"}, {"type": "string", "column", "mode"}.
    """
    result = df.copy()
    for rule in rules:
        rtype = rule.get("type")
        col = rule.get("column")
        if rtype == "map":
            result = map_values(result, col, load_mapping_file(rule["mapping_file"]))
        elif rtype == "number":
            result = format_numbers(result, col, rule["decimals"], rule["mode"])
        elif rtype == "date":
            result = standardize_dates(result, col, rule["fmt"])
        elif rtype == "string":
            result = string_process(result, col, rule["mode"])
        else:
            raise ValueError(f"未知的格式规则类型: {rtype}")
    return result
