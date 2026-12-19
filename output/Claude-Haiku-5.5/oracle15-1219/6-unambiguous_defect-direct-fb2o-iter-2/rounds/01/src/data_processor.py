"""Data format operations, missing value handling, outlier handling and formatting rules."""

import os
import re
import warnings

import pandas as pd

import analysis as an

DATE_FORMAT_ISO = "%Y-%m-%d"
QUOTE_MODES = ("none", "double", "single", "backtick", "chinese", "minimal")
SPLIT_CANDIDATES = [",", "，", ";", "；", "\t", " "]
AGG_FUNCS = ("sum", "mean", "max", "min", "count", "first", "join")
NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "remove_special")


def _check_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(map(str, missing))}")


def _parse_datetime(values):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(values, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(values, errors="coerce")


# ---------------------------------------------------------------------------
# Enumerated value replacement
# ---------------------------------------------------------------------------
def load_mapping_file(path):
    """Read a mapping table (first column: original value, second column: new value)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 csv / xlsx / xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = new
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系。")
    return mapping


def replace_enum(df, column, mapping):
    _check_columns(df, [column])
    out = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        key = str(value).strip()
        return mapping[key] if key in mapping else value

    out[column] = out[column].map(_map)
    return out


# ---------------------------------------------------------------------------
# Row-column transformation
# ---------------------------------------------------------------------------
def rows_to_columns(df, key_columns, value_column, mode="aggregate", agg="sum",
                    connector=", ", prefix="", suffix=""):
    """Row-to-column conversion.

    mode="aggregate": group by key columns and aggregate the value column with agg.
                      agg="join" concatenates values with connector (each value wrapped by prefix/suffix).
    mode="spread":    each key group expands into value_column_1, value_column_2, ... columns.
    """
    if not key_columns:
        raise ValueError("请至少选择一个聚合键字段。")
    _check_columns(df, list(key_columns) + [value_column])
    if value_column in key_columns:
        raise ValueError("值字段不能与键字段相同。")
    keys = list(key_columns)

    if mode == "aggregate":
        if agg == "join":
            grouped = df.groupby(keys, dropna=False, sort=False)[value_column]
            joined = grouped.apply(
                lambda s: connector.join(f"{prefix}{v}{suffix}" for v in s.dropna())
            )
            return joined.reset_index(name=value_column)
        if agg not in AGG_FUNCS:
            raise ValueError(f"不支持的聚合方式：{agg}")
        return df.groupby(keys, dropna=False, sort=False)[value_column].agg(agg).reset_index()

    if mode == "spread":
        tmp = df[keys + [value_column]].copy()
        tmp["_seq"] = tmp.groupby(keys, dropna=False).cumcount() + 1
        wide = tmp.set_index(keys + ["_seq"])[value_column].unstack("_seq")
        wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
        return wide.reset_index()

    raise ValueError(f"不支持的转换模式：{mode}")


# ---------------------------------------------------------------------------
# Column-row transformation
# ---------------------------------------------------------------------------
def detect_delimiter(series):
    """Automatically recognize the most frequent delimiter among comma/semicolon/space/Tab variants."""
    text = series.dropna().astype(str)
    best, best_score = ",", -1
    for candidate in SPLIT_CANDIDATES:
        score = int(text.str.count(re.escape(candidate)).sum())
        if score > best_score:
            best, best_score = candidate, score
    return best


def _split_value(text, delimiter):
    if delimiter == " ":
        parts = re.split(r"\s+", text)
    else:
        parts = text.split(delimiter)
    return [p.strip() for p in parts if p.strip()]


def quote_text(text, quote_mode):
    """Apply a text marking (quoting) mode to a single item."""
    if quote_mode == "none":
        return text
    if quote_mode == "double":
        return f'"{text}"'
    if quote_mode == "single":
        return f"'{text}'"
    if quote_mode == "backtick":
        return f"`{text}`"
    if quote_mode == "chinese":
        return f"“{text}”"
    if quote_mode == "minimal":
        special = any(ch in text for ch in SPLIT_CANDIDATES) or '"' in text
        return '"' + text.replace('"', '""') + '"' if special else text
    raise ValueError(f"不支持的文本标记模式：{quote_mode}")


def columns_to_rows(df, column, delimiter="auto", quote_mode="none", prefix="", suffix=""):
    """Column-to-row conversion: split one delimited column into multiple rows."""
    _check_columns(df, [column])
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{quote_mode}")
    delim = detect_delimiter(df[column]) if delimiter == "auto" else delimiter
    records = []
    for _, row in df.iterrows():
        base = row.to_dict()
        value = row[column]
        if pd.isna(value):
            records.append(base)
            continue
        items = _split_value(str(value), delim)
        if not items:
            records.append(base)
            continue
        for item in items:
            rec = dict(base)
            rec[column] = f"{prefix}{quote_text(item, quote_mode)}{suffix}"
            records.append(rec)
    return pd.DataFrame(records, columns=df.columns)


# ---------------------------------------------------------------------------
# Data formatting
# ---------------------------------------------------------------------------
def format_numeric(df, column, decimals=2, mode="decimal"):
    """Numerical formatting: decimal places, percentage or scientific notation."""
    _check_columns(df, [column])
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    if mode not in NUMERIC_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    out = df.copy()
    values = pd.to_numeric(out[column], errors="coerce")
    if mode == "decimal":
        out[column] = values.round(decimals)
    elif mode == "percent":
        out[column] = values.map(
            lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
    else:
        out[column] = values.map(
            lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return out


def standardize_dates(df, column, date_format=DATE_FORMAT_ISO):
    """Standardize date values to a given strftime format (ISO 8601 by default)."""
    _check_columns(df, [column])
    if str(date_format).upper() == "ISO":
        date_format = DATE_FORMAT_ISO
    out = df.copy()
    original = out[column]
    parsed = _parse_datetime(original)
    formatted = parsed.dt.strftime(date_format)
    out[column] = formatted.where(parsed.notna(), original)
    return out


def process_strings(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    out = df.copy()
    mask = out[column].notna()
    text = out.loc[mask, column].astype(str)
    if mode == "upper":
        text = text.str.upper()
    elif mode == "lower":
        text = text.str.lower()
    elif mode == "title":
        text = text.str.title()
    elif mode == "strip":
        text = text.str.strip()
    elif mode == "remove_spaces":
        text = text.str.replace(r"\s+", "", regex=True)
    else:
        text = text.str.replace(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", regex=True)
    out[column] = out[column].astype(object)
    out.loc[mask, column] = text
    return out


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------
def missing_summary(df):
    """Return (field_table, record_table, rows_with_missing)."""
    total_missing = df.isna().sum()
    field_df = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": total_missing.values,
        "缺失比例(%)": (df.isna().mean() * 100).round(2).values if len(df) else [0.0] * len(df.columns),
    })
    per_row = df.isna().sum(axis=1)
    record_df = (per_row.value_counts().sort_index()
                 .rename_axis("缺失字段数").reset_index(name="记录数"))
    rows_with_missing = int((per_row > 0).sum())
    return field_df, record_df, rows_with_missing


def delete_missing(df, how="any", columns=None):
    if how not in ("any", "all"):
        raise ValueError("删除规则只能是 any 或 all。")
    if columns is not None:
        _check_columns(df, columns)
    return df.dropna(how=how, subset=columns).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a field.

    method: 'mean', 'median', 'mode', 'zero' (numeric only), 'ffill', 'bfill'.
    Returns the filled DataFrame (a copy).
    """
    _check_columns(df, [column])
    method_key = str(method).strip().lower()
    out = df.copy()
    series = out[column]

    if method_key in ("ffill", "bfill"):
        out[column] = series.ffill() if method_key == "ffill" else series.bfill()
        return out

    numeric = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
    if method_key in ("mean", "median", "zero"):
        if not numeric:
            raise ValueError(f"填充方法 '{method}' 仅适用于数值字段。")
        if method_key == "mean":
            fill_value = series.mean()
        elif method_key == "median":
            fill_value = series.median()
        else:
            fill_value = 0
    elif method_key == "mode":
        modes = series.mode(dropna=True)
        fill_value = modes.iloc[0] if not modes.empty else None
    else:
        raise ValueError(f"不支持的填充方法：{method}")

    if fill_value is not None and not pd.isna(fill_value):
        out[column] = series.fillna(fill_value)
    return out


# ---------------------------------------------------------------------------
# Outliers and Z-score
# ---------------------------------------------------------------------------
def handle_outliers(df, column, action="mark", method="iqr", threshold=None):
    """Handle outliers of a numeric field.

    method: 'iqr' (threshold = k, default 1.5) or 'zscore' (threshold, default 3.0).
    action: 'mark' (add boolean marker column), 'remove' (delete outlier rows),
            'clip' (replace by bounds), 'median' (replace by median).
    """
    _check_columns(df, [column])
    if action not in ("mark", "remove", "clip", "median"):
        raise ValueError(f"不支持的异常值处理方式：{action}")
    series = pd.to_numeric(df[column], errors="coerce")
    if method == "iqr":
        k = 1.5 if threshold is None else threshold
        lower, upper = an.iqr_bounds(series, k)
    elif method == "zscore":
        t = 3.0 if threshold is None else threshold
        lower, upper = an.zscore_bounds(series, t)
    else:
        raise ValueError(f"不支持的异常值检测方法：{method}")

    mask = (series < lower) | (series > upper)
    out = df.copy()
    if action == "mark":
        out[f"{column}_异常标记"] = mask.values
    elif action == "remove":
        out = out[~mask].reset_index(drop=True)
    elif action == "clip":
        if pd.isna(lower) or pd.isna(upper):
            return out
        out[column] = series.clip(lower=lower, upper=upper)
    else:
        if series.dropna().empty:
            return out
        out.loc[mask.values, column] = series.median()
    return out


def zscore_transform(df, column):
    """Z-score normalization: add a new column '<column>_Z值'."""
    _check_columns(df, [column])
    out = df.copy()
    series = pd.to_numeric(out[column], errors="coerce")
    out[f"{column}_Z值"] = an.zscore_series(series).values
    return out


# ---------------------------------------------------------------------------
# Export format rules
# ---------------------------------------------------------------------------
def apply_format_rules(df, rules):
    """Apply configured formatting rules (in order) to a DataFrame copy."""
    out = df.copy()
    for rule in rules or []:
        column = rule.get("column")
        if column not in out.columns:
            continue
        kind = rule.get("type")
        if kind == "enum":
            out = replace_enum(out, column, rule["mapping"])
        elif kind == "numeric":
            out = format_numeric(out, column, rule.get("decimals", 2), rule.get("mode", "decimal"))
        elif kind == "date":
            out = standardize_dates(out, column, rule.get("format", DATE_FORMAT_ISO))
        elif kind == "string":
            out = process_strings(out, column, rule.get("mode", "strip"))
    return out
