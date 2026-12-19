"""Data formatting: enumerated value mapping, numeric formatting,
date standardization and string processing."""

import json
import os
import warnings

import pandas as pd

NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%Y年%m月%d日", "%Y%m%d")
_SPECIAL_PATTERN = r"[^0-9A-Za-z\u4e00-\u9fff\s]"


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def load_mapping(path: str) -> dict:
    """Load a key-value mapping table.

    .json: an object {"原值": "新值"}.
    .csv/.xlsx/.xls: the first column holds original values, the second new values.
    """
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("JSON 映射文件必须是对象格式 {原值: 新值}。")
        return {str(k): v for k, v in data.items()}
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("仅支持 .csv、.xlsx、.xls 或 .json 格式的映射表。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = None if pd.isna(new) else new
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def replace_enum(df: pd.DataFrame, column: str, mapping: dict,
                 keep_unmapped: bool = True) -> pd.DataFrame:
    """Replace enumerated values using a mapping table."""
    _check_column(df, column)

    def _map(value):
        if pd.isna(value):
            return value
        key = str(value)
        if key in mapping:
            return mapping[key]
        return value if keep_unmapped else None

    out = df.copy()
    out[column] = df[column].map(_map)
    return out


def format_numeric(df: pd.DataFrame, column: str, mode: str, decimals: int = 2) -> pd.DataFrame:
    """Numeric formatting: 'decimal' (rounding), 'percent' or 'scientific' notation."""
    _check_column(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError(f"不支持的数值格式化方式: {mode}")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 15:
        raise ValueError("小数位数必须是 0 到 15 之间的整数。")
    numeric = pd.to_numeric(df[column], errors="coerce")
    out = df.copy()
    if mode == "decimal":
        out[column] = numeric.round(decimals)
    elif mode == "percent":
        out[column] = numeric.map(lambda v: None if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        out[column] = numeric.map(lambda v: None if pd.isna(v) else f"{v:.{decimals}e}")
    return out


def standardize_dates(df: pd.DataFrame, column: str, fmt: str) -> pd.DataFrame:
    """Parse dates in a column and write them back using one unified format.
    Unparseable values become empty."""
    _check_column(df, column)
    if not fmt:
        raise ValueError("请指定日期格式。")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    out = df.copy()
    out[column] = parsed.dt.strftime(fmt)
    return out


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: upper/lower/title case, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    text = df[column].map(lambda v: v if pd.isna(v) else str(v))
    if mode == "upper":
        result = text.str.upper()
    elif mode == "lower":
        result = text.str.lower()
    elif mode == "title":
        result = text.str.title()
    elif mode == "trim":
        result = text.str.strip()
    elif mode == "remove_spaces":
        result = text.str.replace(r"\s+", "", regex=True)
    else:
        result = text.str.replace(_SPECIAL_PATTERN, "", regex=True)
    out = df.copy()
    out[column] = result
    return out


def apply_format_rules(df: pd.DataFrame, rules) -> pd.DataFrame:
    """Apply a list of format rule dicts to df and return the result.

    Rule types:
      {"type": "mapping", "column", "mapping", "keep_unmapped"}
      {"type": "numeric", "column", "mode", "decimals"}
      {"type": "date", "column", "format"}
      {"type": "string", "column", "mode"}
    """
    out = df
    for rule in rules:
        kind = rule.get("type")
        if kind == "mapping":
            out = replace_enum(out, rule["column"], rule["mapping"], rule.get("keep_unmapped", True))
        elif kind == "numeric":
            out = format_numeric(out, rule["column"], rule["mode"], rule.get("decimals", 2))
        elif kind == "date":
            out = standardize_dates(out, rule["column"], rule["format"])
        elif kind == "string":
            out = process_strings(out, rule["column"], rule["mode"])
        else:
            raise ValueError(f"未知的格式规则类型: {kind}")
    return out
