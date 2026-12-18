"""Data format operations, formatting rules and data cleaning transformations."""
from __future__ import annotations

import datetime as dt
import os
import re
import warnings
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from analysis import compute_bounds, outlier_mask, zscore_scores
from data_loader import TYPE_NUMERICAL, classify_column

DELIMITER_CANDIDATES = (",", ";", " ", "\t", "，", "；")
QUOTE_MODES = ("none", "single", "double")
AGG_FUNCTIONS = ("first", "sum", "join")
NUMBER_STYLES = ("decimal", "percent", "scientific")
ISO_DATE_FORMAT = "%Y-%m-%d"
ISO_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S"
ZSCORE_SUFFIX = "_zscore"
OUTLIER_FLAG_SUFFIX = "_异常标记"
OUTLIER_STRATEGIES = ("mark", "clip", "median", "delete")
MAX_DECIMALS = 15
DEFAULT_CONNECTOR = ", "

STRING_TRANSFORMS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "trim": lambda s: re.sub(r"\s+", " ", s).strip(),
    "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
}


def _check_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _to_numeric_checked(series: pd.Series, column: Any) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce").astype(float)
    if int(numeric.isna().sum()) > int(series.isna().sum()):
        raise ValueError(f"字段“{column}”包含无法识别为数值的内容。")
    return numeric


def _normalize_key(value: Any) -> str:
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value).strip()


# ---------------------------------------------------------------------------
# Enumerated value replacement
# ---------------------------------------------------------------------------
def replace_enum_values(df: pd.DataFrame, column: Any, mapping: Dict[Any, Any]) -> pd.DataFrame:
    """Replace enumerated values of a field according to a key-value mapping."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空，无法执行替换。")
    normalized = {_normalize_key(k): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: normalized.get(_normalize_key(v), v) if pd.notna(v) else v
    )
    return result


def load_mapping_file(file_path: str) -> Dict[str, Any]:
    """Load a two-column mapping table (original value -> new value) from xlsx/xls/csv."""
    if not isinstance(file_path, str) or not file_path.strip():
        raise ValueError("映射文件路径不能为空。")
    path = os.path.abspath(os.path.expanduser(file_path.strip().strip('"').strip("'")))
    if not os.path.isfile(path):
        raise ValueError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, header=None)
        elif ext == ".csv":
            table = pd.read_csv(path, header=None, encoding="utf-8-sig")
        else:
            raise ValueError("映射文件仅支持 .xlsx、.xls 或 .csv 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射文件失败：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：第一列为原值，第二列为新值。")
    mapping: Dict[str, Any] = {}
    for _, row in table.iloc[:, :2].iterrows():
        key, value = row.iloc[0], row.iloc[1]
        if pd.isna(key):
            continue
        mapping[_normalize_key(key)] = value
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系。")
    return mapping


# ---------------------------------------------------------------------------
# Numerical formatting, dates and strings
# ---------------------------------------------------------------------------
def format_numeric(df: pd.DataFrame, column: Any, decimals: int = 2, style: str = "decimal") -> pd.DataFrame:
    """Format a numerical field: decimal places, percentage or scientific notation."""
    _check_column(df, column)
    if style not in NUMBER_STYLES:
        raise ValueError("数值格式无效，可选：decimal、percent、scientific。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > MAX_DECIMALS:
        raise ValueError(f"小数位数必须是 0 到 {MAX_DECIMALS} 之间的整数。")
    numeric = _to_numeric_checked(df[column], column)
    result = df.copy()
    if style == "decimal":
        result[column] = numeric.round(decimals)
    elif style == "percent":
        result[column] = numeric.map(lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else np.nan)
    else:
        result[column] = numeric.map(lambda v: f"{v:.{decimals}e}" if pd.notna(v) else np.nan)
    return result


def standardize_dates(df: pd.DataFrame, column: Any, date_format: str = "iso_date") -> pd.DataFrame:
    """Standardize a date field to ISO 8601 or a custom strftime format.

    date_format: 'iso_date' (YYYY-MM-DD), 'iso_datetime' (YYYY-MM-DDTHH:MM:SS) or a custom strftime pattern.
    Values that cannot be parsed as dates are kept unchanged.
    """
    _check_column(df, column)
    if date_format == "iso_date":
        pattern = ISO_DATE_FORMAT
    elif date_format == "iso_datetime":
        pattern = ISO_DATETIME_FORMAT
    else:
        pattern = (date_format or "").strip()
        if not pattern or "%" not in pattern:
            raise ValueError("自定义日期格式无效，需包含 strftime 占位符（如 %Y-%m-%d）。")
        try:
            dt.datetime(2000, 1, 1).strftime(pattern)
        except ValueError as exc:
            raise ValueError(f"自定义日期格式无效：{exc}") from exc
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    result = df.copy()
    output = series.astype(object).copy()
    mask = parsed.notna()
    if mask.any():
        formatted = parsed[mask].dt.strftime(pattern).astype(object).values
        output[mask] = formatted
    result[column] = output
    return result


def process_strings(df: pd.DataFrame, column: Any, mode: str = "trim") -> pd.DataFrame:
    """Process string values: case conversion, space removal or special character filtering."""
    _check_column(df, column)
    if mode not in STRING_TRANSFORMS:
        raise ValueError(f"字符串处理方式无效，可选：{'、'.join(STRING_TRANSFORMS.keys())}。")
    transform = STRING_TRANSFORMS[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: transform(str(v)) if pd.notna(v) else v)
    return result


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------
def missing_value_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """Return missing value statistics by field and by record."""
    total = int(len(df))
    counts = [int(df[c].isna().sum()) for c in df.columns]
    ratios = [round(c / total, 4) if total else 0.0 for c in counts]
    fields = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": counts,
        "缺失比例": ratios,
    })
    records_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "records_with_missing": records_with_missing,
        "record_missing_ratio": round(records_with_missing / total, 4) if total else 0.0,
        "fields": fields,
    }


def drop_missing_rows(df: pd.DataFrame, columns: Optional[Sequence[Any]] = None) -> pd.DataFrame:
    """Delete records containing missing values in the given columns (all columns if None)."""
    if columns:
        for column in columns:
            _check_column(df, column)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def _resolve_fill_value(series: pd.Series, method: str) -> Any:
    method = str(method).strip()
    if method in ("mean", "median"):
        numeric = _to_numeric_checked(series, series.name)
        if numeric.dropna().empty:
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        return float(numeric.mean()) if method == "mean" else float(numeric.median())
    if method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        return modes.iloc[0]
    if method.startswith("custom:"):
        raw = method[len("custom:"):].strip()
        if raw == "":
            raise ValueError("自定义填充值不能为空。")
        if classify_column(series) == TYPE_NUMERICAL:
            try:
                number = float(raw)
            except ValueError as exc:
                raise ValueError("数值字段的自定义填充值必须是数字。") from exc
            if number.is_integer() and pd.api.types.is_integer_dtype(series):
                return int(number)
            return number
        return raw
    raise ValueError("填充方式无效，可选：mean、median、mode、custom:<值>。")


def handle_missing_values_fill(df: pd.DataFrame, column: Any, method: str) -> pd.DataFrame:
    """Fill missing values of a field.

    method: 'mean', 'median', 'mode' or 'custom:<value>'.
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    fill_value = _resolve_fill_value(series, method)
    result[column] = series.fillna(fill_value)
    return result


# ---------------------------------------------------------------------------
# Outliers
# ---------------------------------------------------------------------------
def zscore_transform(df: pd.DataFrame, column: Any, new_column: Optional[str] = None) -> pd.DataFrame:
    """Add a Z-score normalized column for a numerical field."""
    _check_column(df, column)
    numeric = _to_numeric_checked(df[column], column)
    result = df.copy()
    name = new_column or f"{column}{ZSCORE_SUFFIX}"
    result[name] = zscore_scores(numeric).values
    return result


def handle_outliers(df: pd.DataFrame, column: Any, strategy: str, method: str = "iqr",
                    threshold: float = 3.0) -> pd.DataFrame:
    """Handle outliers of a numerical field.

    strategy: 'mark' (add boolean flag column), 'clip' (cap at bounds),
              'median' (replace with median) or 'delete' (remove records).
    """
    _check_column(df, column)
    if strategy not in OUTLIER_STRATEGIES:
        raise ValueError("异常值处理方式无效，可选：mark、clip、median、delete。")
    values = _to_numeric_checked(df[column], column)
    low, high = compute_bounds(values, method, threshold)
    mask = outlier_mask(values, method, threshold)
    result = df.copy()
    if strategy == "mark":
        result[f"{column}{OUTLIER_FLAG_SUFFIX}"] = mask.values
    elif strategy == "clip":
        result[column] = values.clip(lower=low, upper=high)
    elif strategy == "median":
        result[column] = values.mask(mask, float(values.median()))
    else:
        result = df.loc[~mask.values].reset_index(drop=True)
    return result


# ---------------------------------------------------------------------------
# Row-column transformations
# ---------------------------------------------------------------------------
def row_to_column(df: pd.DataFrame, key_columns: Sequence[Any], pivot_column: Any, value_column: Any,
                  aggfunc: str = "first", connector: str = DEFAULT_CONNECTOR,
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Convert rows to columns: records sharing the aggregation key are merged into one row.

    The values of pivot_column become new column names and value_column provides the cell values.
    aggfunc: 'first', 'sum' or 'join' (joined by connector).
    """
    keys = list(key_columns)
    if not keys:
        raise ValueError("请至少指定一个聚合关键字段。")
    for column in keys + [pivot_column, value_column]:
        _check_column(df, column)
    if len(set(keys + [pivot_column, value_column])) != len(keys) + 2:
        raise ValueError("聚合关键字段、列字段与值字段不能重复。")
    if aggfunc not in AGG_FUNCTIONS:
        raise ValueError("聚合方式无效，可选：first、sum、join。")
    group_columns = keys + [pivot_column]
    grouped = df.groupby(group_columns, dropna=False, sort=False)[value_column]
    if aggfunc == "join":
        aggregated = grouped.agg(lambda s: connector.join(str(v) for v in s.dropna()))
    else:
        aggregated = grouped.agg(aggfunc)
    wide = aggregated.unstack(pivot_column).reset_index()
    wide.columns = [c if c in keys else f"{prefix}{c}{suffix}" for c in wide.columns]
    wide.columns.name = None
    return wide


def detect_delimiter(series: pd.Series, sample_size: int = 200) -> str:
    """Automatically recognize the most frequent delimiter in a text column."""
    sample = series.dropna().astype(str).head(sample_size)
    if sample.empty:
        raise ValueError("该字段没有可用于识别分隔符的内容。")
    best: Optional[str] = None
    best_count = 0
    for delimiter in DELIMITER_CANDIDATES:
        count = int(sample.str.count(re.escape(delimiter)).sum())
        if count > best_count:
            best, best_count = delimiter, count
    if best is None:
        raise ValueError("无法自动识别分隔符，请手动指定（逗号、分号、空格或制表符）。")
    return best


def _split_tokens(value: Any, delimiter: str) -> List[str]:
    if pd.isna(value):
        return []
    return [token.strip() for token in str(value).split(delimiter) if token.strip() != ""]


def _wrap_token(token: str, prefix: str, suffix: str, quote_mode: str) -> str:
    text = f"{prefix}{token}{suffix}"
    if quote_mode == "single":
        return f"'{text}'"
    if quote_mode == "double":
        return f'"{text}"'
    return text


def column_to_row(df: pd.DataFrame, column: Any, delimiter: Optional[str] = None,
                  quote_mode: str = "none", prefix: str = "", suffix: str = "",
                  merge: bool = False, connector: str = DEFAULT_CONNECTOR) -> pd.DataFrame:
    """Convert a delimited column into rows (row-by-row mode).

    delimiter: None for automatic recognition, otherwise the delimiter character.
    quote_mode: 'none', 'single' or 'double' text marking.
    merge: False to explode into one row per token; True to join tokens back into one cell with connector.
    """
    _check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("文本标记方式无效，可选：none、single、double。")
    chosen = delimiter if delimiter else detect_delimiter(df[column])
    token_lists = df[column].map(
        lambda v: [_wrap_token(t, prefix, suffix, quote_mode) for t in _split_tokens(v, chosen)]
    )
    result = df.copy()
    if merge:
        result[column] = token_lists.map(lambda items: connector.join(items))
        return result
    result[column] = token_lists
    return result.explode(column, ignore_index=True)


# ---------------------------------------------------------------------------
# Formatting rules
# ---------------------------------------------------------------------------
def apply_formatting_rules(df: pd.DataFrame, rules: Optional[Sequence[Dict[str, Any]]]) -> pd.DataFrame:
    """Apply a list of formatting rules to a copy of df.

    Rule formats:
      {"op": "enum", "column": c, "mapping": {...}}
      {"op": "number", "column": c, "decimals": 2, "style": "decimal"}
      {"op": "date", "column": c, "date_format": "iso_date"}
      {"op": "string", "column": c, "mode": "trim"}
    """
    result = df.copy()
    for rule in rules or []:
        op = rule.get("op")
        column = rule.get("column")
        if op == "enum":
            result = replace_enum_values(result, column, rule["mapping"])
        elif op == "number":
            result = format_numeric(result, column, rule.get("decimals", 2), rule.get("style", "decimal"))
        elif op == "date":
            result = standardize_dates(result, column, rule.get("date_format", "iso_date"))
        elif op == "string":
            result = process_strings(result, column, rule.get("mode", "trim"))
        else:
            raise ValueError(f"未知的格式化规则：{op}")
    return result
