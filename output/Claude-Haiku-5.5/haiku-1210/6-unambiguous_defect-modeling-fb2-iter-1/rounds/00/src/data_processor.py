"""Data format operations, missing value handling, and formatting rules."""
import os
import re
import warnings
from dataclasses import dataclass
from typing import Optional

import pandas as pd
from pandas.api import types as ptypes

DELIMITER_ALIASES = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
AUTO_DELIMITERS = [",", ";", "\t", " "]
QUOTE_TRIGGERS = (",", ";", "\t", '"', "\n", "\r")
TEXT_QUALIFIER_MODES = ("none", "all", "non_numeric", "minimal")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
NUMBER_MODES = ("decimal", "percent", "scientific")
BINNING_CHECK = ("width", "frequency")


@dataclass
class FormattingRule:
    """Formatting configuration applied during export or formatting operations."""
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "ISO"
    string_mode: Optional[str] = None


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _is_numeric(series):
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _is_number(text):
    try:
        float(text)
        return True
    except (TypeError, ValueError):
        return False


def validate_date_format(fmt):
    """Raise ValueError if the strftime-style format is invalid."""
    try:
        pd.Timestamp(2000, 1, 31).strftime(fmt)
    except (ValueError, TypeError):
        raise ValueError("日期格式无效，请使用 strftime 格式，如 %Y-%m-%d。")


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def missing_value_summary(df):
    """Return (by_field DataFrame, by_record Series) missing value statistics."""
    total = len(df)
    counts = [int(df[c].isna().sum()) for c in df.columns]
    ratios = [c / total if total else 0.0 for c in counts]
    by_field = pd.DataFrame({
        "field": [str(c) for c in df.columns],
        "missingCount": counts,
        "missingRatio": ratios,
    })
    by_record = df.isna().sum(axis=1).astype(int)
    return by_field, by_record


def delete_missing_records(df, columns=None, how="any"):
    """Delete records with missing values in the given columns (all columns if None)."""
    if how not in ("any", "all"):
        raise ValueError("删除方式无效。")
    if columns:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns, how=how).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a field.

    method: 'mean' | 'median' | 'mode' | 'ffill' | 'bfill' | 'constant:<value>'
    Returns the filled DataFrame (a copy).
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    numeric = _is_numeric(series)
    key = str(method).strip()
    lowered = key.lower()

    if lowered in ("ffill", "bfill"):
        result[column] = series.ffill() if lowered == "ffill" else series.bfill()
        return result

    if lowered == "mean":
        if not numeric:
            raise ValueError("均值填充仅适用于数值型字段。")
        fill = series.mean()
    elif lowered == "median":
        if not numeric:
            raise ValueError("中位数填充仅适用于数值型字段。")
        fill = series.median()
    elif lowered == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        fill = modes.iloc[0]
    elif lowered.startswith("constant:"):
        raw = key.split(":", 1)[1]
        if raw == "":
            raise ValueError("常量填充值不能为空。")
        if numeric:
            try:
                fill = float(raw)
            except ValueError:
                raise ValueError("数值型字段的填充常量必须是数字。")
        else:
            fill = raw
    else:
        raise ValueError(f"不支持的填充方法：{method}")

    if pd.isna(fill):
        raise ValueError("该字段全部为缺失值，无法计算填充值。")
    result[column] = series.fillna(fill)
    return result


# ---------------------------------------------------------------------------
# Row-to-column / column-to-row
# ---------------------------------------------------------------------------

def row_to_column(df, key_column, value_column, connector=",", prefix="", suffix=""):
    """Aggregate value_column per key_column, joining values with connector.

    Returns a DataFrame with two columns: key_column and value_column.
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")

    def _join(values):
        return connector.join(f"{prefix}{v}{suffix}" for v in values.dropna())

    result = df.groupby(key_column, sort=False)[value_column].agg(_join).reset_index()
    return result


def detect_delimiter(text):
    """Return the most frequent delimiter among comma/semicolon/Tab/space, or None."""
    best, best_count = None, 0
    for delim in AUTO_DELIMITERS:
        count = text.count(delim)
        if count > best_count:
            best, best_count = delim, count
    return best


def resolve_delimiter(delimiter):
    """Normalize delimiter option: 'auto', alias name, or literal character."""
    if delimiter is None or delimiter == "" or delimiter.lower() == "auto":
        return "auto"
    return DELIMITER_ALIASES.get(delimiter.lower(), delimiter)


def _split_cell(value, delimiter):
    if pd.isna(value):
        return []
    text = str(value)
    delim = detect_delimiter(text) if delimiter == "auto" else delimiter
    if delim is None:
        stripped = text.strip()
        return [stripped] if stripped else []
    parts = text.split() if delim == " " else text.split(delim)
    return [p.strip() for p in parts if p.strip() != ""]


def _qualify(text, mode):
    if mode == "none":
        return text
    if mode == "all":
        need = True
    elif mode == "non_numeric":
        need = not _is_number(text)
    else:  # minimal
        need = any(ch in text for ch in QUOTE_TRIGGERS)
    if need:
        return '"' + text.replace('"', '""') + '"'
    return text


def column_to_row(df, column, delimiter="auto", text_qualifier="none", prefix="", suffix=""):
    """Split each cell of column by delimiter into separate rows.

    delimiter: 'auto' | 'comma' | 'semicolon' | 'space' | 'tab' | literal char
    text_qualifier: 'none' | 'all' | 'non_numeric' | 'minimal'
    """
    _check_column(df, column)
    if text_qualifier not in TEXT_QUALIFIER_MODES:
        raise ValueError("不支持的文本标识模式。")
    resolved = resolve_delimiter(delimiter)

    def expand(value):
        items = _split_cell(value, resolved)
        return [_qualify(f"{prefix}{item}{suffix}", text_qualifier) for item in items]

    temp = df.copy()
    temp[column] = temp[column].map(expand)
    result = temp.explode(column, ignore_index=True)
    result = result[result[column].notna()].reset_index(drop=True)
    return result


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def load_mapping_table(path):
    """Load a key-value mapping table (first column: original, second: new) as a dict."""
    if not path or not os.path.isfile(path):
        raise ValueError("映射文件不存在，请检查路径。")
    lower = path.lower()
    if lower.endswith(".csv"):
        df = _read_csv_any_encoding(path)
    elif lower.endswith((".xlsx", ".xls")):
        try:
            df = pd.read_excel(path)
        except Exception as exc:
            raise ValueError(f"读取映射文件失败：{exc}")
    else:
        raise ValueError("映射文件仅支持 csv、xlsx、xls 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    df = df.iloc[:, :2].dropna(how="all")
    return {
        str(k).strip(): ("" if pd.isna(v) else str(v))
        for k, v in zip(df.iloc[:, 0], df.iloc[:, 1])
    }


def _read_csv_any_encoding(path):
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError:
            continue
        except Exception as exc:
            raise ValueError(f"读取映射文件失败：{exc}")
    raise ValueError("映射文件编码无法识别，请使用 UTF-8 或 GBK 编码。")


def replace_enum_values(df, column, mapping):
    """Replace enumerated values using mapping dict; unmatched values are kept."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    normalized = {str(k).strip(): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else normalized.get(str(v).strip(), v)
    )
    return result


def format_numeric(df, column, decimal_places=2, mode="decimal"):
    """Format numeric field: 'decimal' (rounded float), 'percent' or 'scientific' (strings)."""
    _check_column(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError("不支持的数值格式。")
    if not isinstance(decimal_places, int) or decimal_places < 0 or decimal_places > 10:
        raise ValueError("小数位数必须为 0~10 之间的整数。")
    result = df.copy()
    original = result[column]
    converted = pd.to_numeric(original, errors="coerce")
    if converted.isna().sum() > original.isna().sum():
        raise ValueError(f"字段 '{column}' 中包含无法转换为数值的内容。")
    dp = decimal_places
    if mode == "decimal":
        result[column] = converted.round(dp)
    elif mode == "percent":
        result[column] = converted.map(lambda v: v if pd.isna(v) else f"{v * 100:.{dp}f}%")
    else:
        result[column] = converted.map(lambda v: v if pd.isna(v) else f"{v:.{dp}e}")
    return result


def standardize_dates(df, column, date_format="ISO"):
    """Standardize date values to ISO 8601 (YYYY-MM-DD) or a custom strftime format."""
    _check_column(df, column)
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    if str(date_format).upper() == "ISO":
        fmt = "%Y-%m-%d"
    else:
        validate_date_format(date_format)
        fmt = date_format
    formatted = parsed.dt.strftime(fmt)
    result[column] = formatted.where(parsed.notna(), result[column])
    return result


def process_strings(df, column, mode):
    """String processing: upper, lower, title, trim, remove_spaces, filter_special."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理模式。")
    funcs = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "trim": lambda t: t.strip(),
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "filter_special": lambda t: re.sub(r"[^\w\s]", "", t),
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_formatting_rule(df, rule, date_columns=()):
    """Apply a FormattingRule: numeric columns by decimal/number format, date columns,
    and string processing for text columns."""
    result = df.copy()
    for column in list(df.columns):
        if _is_numeric(df[column]):
            result = format_numeric(result, column, rule.decimal_places, rule.number_format)
    for column in date_columns:
        if column in result.columns:
            result = standardize_dates(result, column, rule.date_format)
    if rule.string_mode:
        for column in list(df.columns):
            if column in date_columns or _is_numeric(df[column]):
                continue
            if ptypes.is_object_dtype(df[column]) or ptypes.is_string_dtype(df[column]):
                result = process_strings(result, column, rule.string_mode)
    return result
