"""Data transformation, formatting and cleaning operations."""

import re
import warnings

import pandas as pd

try:
    from .analysis import (
        first_mode, is_numeric_series, outlier_bounds, outlier_mask, require_numeric, to_python,
    )
except ImportError:
    from analysis import (
        first_mode, is_numeric_series, outlier_bounds, outlier_mask, require_numeric, to_python,
    )

FILL_METHODS = ("mean", "median", "mode")
QUOTE_CHARS = {"none": "", "single": "'", "double": '"'}
NUMERIC_FORMAT_MODES = ("fixed", "percent", "scientific")
DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
SPECIAL_CHAR_PATTERN = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]")


def _check_columns(df, columns):
    for col in columns:
        if col not in df.columns:
            raise ValueError(f"字段 '{col}' 不存在。")


# ---------------------------------------------------------------- missing values

def missing_statistics(df):
    """Record-level missing value statistics."""
    total = int(len(df))
    rows_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_rows": total,
        "rows_with_missing": rows_missing,
        "complete_rows": total - rows_missing,
        "missing_ratio": (rows_missing / total) if total else 0.0,
    }


def drop_missing_rows(df, columns=None):
    """Delete records containing missing values in the given columns (all columns if None)."""
    if columns:
        _check_columns(df, columns)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """
    Fill missing values of a column.
    method: 'mean', 'median' (numerical fields only), 'mode' (most frequent value; any field
    type), or 'custom:<number>' (numerical fields only).
    Returns the filled DataFrame (a copy).
    """
    method_key = str(method).strip().lower()

    if method_key == "mode":
        _check_columns(df, [column])
        series = df[column]
        value = first_mode(series)
        if pd.isna(value):
            raise ValueError("字段没有有效众数，无法填充。")
        result = df.copy()
        filled = series.fillna(value)
        if is_numeric_series(series) and not filled.isna().any():
            non_null = series.dropna()
            if bool((non_null % 1 == 0).all()) and float(value).is_integer():
                filled = filled.astype("int64")
        result[column] = filled
        return result

    series = require_numeric(df, column)
    if method_key == "mean":
        value = series.mean()
    elif method_key == "median":
        value = series.median()
    elif method_key.startswith("custom:"):
        raw = str(method).strip()[len("custom:"):]
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError("自定义填充值必须是数字。") from exc
    else:
        raise ValueError("不支持的填充方式，可选：mean、median、mode 或 custom:数值。")
    if pd.isna(value):
        raise ValueError("无法计算填充值（字段全部缺失）。")
    result = df.copy()
    result[column] = series.fillna(value)
    return result


# ---------------------------------------------------------------- outliers

def handle_outliers(df, column, action, method="iqr", threshold=3.0):
    """
    Handle outliers of a numeric column.
    action: 'mark' adds boolean column '<column>_outlier';
            'replace' caps outliers to the boundary values.
    """
    series = require_numeric(df, column)
    result = df.copy()
    if action == "mark":
        result[f"{column}_outlier"] = outlier_mask(df, column, method, threshold)
    elif action == "replace":
        lower, upper = outlier_bounds(series, method, threshold)
        result[column] = series.clip(lower=lower, upper=upper)
    else:
        raise ValueError("不支持的异常值处理方式，可选：mark 或 replace。")
    return result


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df, key_column, value_column, delimiter=",", connector=":", prefix="", suffix=""):
    """
    Row-to-column conversion: group rows by key_column and merge the values of value_column
    into one cell per key. Each value is wrapped as prefix+value+suffix and values are
    joined by delimiter. The output 'combined' column is key + connector + merged cell.
    """
    _check_columns(df, [key_column, value_column])
    records = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column].dropna()]
        cell = delimiter.join(items)
        records.append({
            key_column: key,
            value_column: cell,
            "combined": f"{key}{connector}{cell}",
        })
    return pd.DataFrame(records, columns=[key_column, value_column, "combined"])


def _quote_value(value, quote_char):
    if pd.isna(value):
        text = ""
    else:
        text = str(value)
    if quote_char:
        text = text.replace(quote_char, quote_char * 2)
        text = f"{quote_char}{text}{quote_char}"
    return text


def column_to_row(df, columns, connector="=", include_names=False, quote="none",
                  prefix="", suffix="", output_column="row_text"):
    """
    Column-to-row conversion (row-by-row mode). For each record the selected columns are
    concatenated with a comma delimiter (always ','). Each piece is optionally written as
    'column_name + connector + value', wrapped with prefix/suffix, and value text marking
    ('none', 'single' or 'double' quotes) is applied.
    """
    _check_columns(df, columns)
    if quote not in QUOTE_CHARS:
        raise ValueError("不支持的文本标记方式，可选：none、single、double。")
    quote_char = QUOTE_CHARS[quote]
    lines = []
    for _, row in df.iterrows():
        pieces = []
        for col in columns:
            text = _quote_value(row[col], quote_char)
            if include_names:
                text = f"{col}{connector}{text}"
            pieces.append(f"{prefix}{text}{suffix}")
        lines.append(",".join(pieces))
    return pd.DataFrame({output_column: lines})


# ---------------------------------------------------------------- formatting

def parse_mapping_text(text):
    """Parse 'key=value' pairs separated by ';' (or line breaks) into a dict."""
    mapping = {}
    for part in re.split(r"[;\n]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射项 '{part}' 格式错误，应为 key=value。")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"映射项 '{part}' 的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("未输入有效的映射关系。")
    return mapping


def replace_enum(df, column, mapping):
    """Replace enumerated values using a mapping dict (original value as string -> new value)."""
    _check_columns(df, [column])
    result = df.copy()
    result[column] = result[column].apply(
        lambda v: mapping.get(str(to_python(v)), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df, column, mode="fixed", decimals=2):
    """Numeric formatting: fixed decimals, percentage string, or scientific notation string."""
    series = require_numeric(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("不支持的数值格式，可选：fixed、percent、scientific。")
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    if mode == "fixed":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = [f"{v * 100:.{decimals}f}%" if pd.notna(v) else v for v in series]
    else:
        result[column] = [f"{v:.{decimals}e}" if pd.notna(v) else v for v in series]
    return result


def standardize_dates(df, column, fmt="date"):
    """Standardize date values to ISO 8601. Unparseable values are kept unchanged."""
    _check_columns(df, [column])
    if fmt not in DATE_FORMATS:
        raise ValueError("不支持的日期格式，可选：date（YYYY-MM-DD）或 datetime（ISO 8601 日期时间）。")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    result[column] = [
        p.strftime(DATE_FORMATS[fmt]) if pd.notna(p) else orig
        for p, orig in zip(parsed, result[column])
    ]
    return result


def _string_transform(value, mode):
    if pd.isna(value):
        return value
    text = str(value)
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip":
        return text.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return SPECIAL_CHAR_PATTERN.sub("", text)
    raise ValueError("不支持的字符串处理方式。")


def process_strings(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理方式。")
    result = df.copy()
    result[column] = result[column].apply(lambda v: _string_transform(v, mode))
    return result


# ---------------------------------------------------------------- format rules

def describe_rule(rule):
    """Human-readable description of a formatting rule."""
    kind = rule["type"]
    if kind == "mapping":
        pairs = ";".join(f"{k}={v}" for k, v in rule["mapping"].items())
        return f"枚举替换 [{rule['column']}]: {pairs}"
    if kind == "numeric":
        return f"数值格式化 [{rule['column']}]: {rule['mode']}, 小数位 {rule['decimals']}"
    if kind == "date":
        return f"日期标准化 [{rule['column']}]: {rule['fmt']}"
    if kind == "string":
        return f"字符串处理 [{rule['column']}]: {rule['mode']}"
    return f"未知规则: {kind}"


def apply_rules(df, rules):
    """Apply a list of formatting rules to a copy of df. Rules whose column is missing are skipped."""
    result = df.copy()
    for rule in rules:
        column = rule["column"]
        if column not in result.columns:
            continue
        kind = rule["type"]
        if kind == "mapping":
            result = replace_enum(result, column, rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(result, column, rule["mode"], rule["decimals"])
        elif kind == "date":
            result = standardize_dates(result, column, rule["fmt"])
        elif kind == "string":
            result = process_strings(result, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则类型: {kind}")
    return result
