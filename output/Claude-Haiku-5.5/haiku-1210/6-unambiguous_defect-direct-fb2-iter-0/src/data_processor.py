"""Data format operations and content cleaning: missing values, outliers, transformations and formatting."""
import os
import re
import warnings

import pandas as pd

import analysis

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill", "constant")
OUTLIER_DETECT_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "replace", "remove")
QUOTE_MODES = ("none", "all", "minimal")
QUOTE_CHARS = ("", '"', "'")
NUMERIC_FORMAT_MODES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
DATE_FORMATS = {"ISO": "%Y-%m-%d", "ISO_DATETIME": "%Y-%m-%dT%H:%M:%S"}


# ---------------------------------------------------------------- helpers

def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _require_numeric(df, column):
    _check_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值型，无法执行该操作。")


# ---------------------------------------------------------------- missing values

def missing_statistics(df):
    """Return (field-level table, record-level dict) of missing value statistics."""
    total = len(df)
    field_df = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": [int(df[c].isna().sum()) for c in df.columns],
    })
    field_df["缺失比例"] = field_df["缺失数"].map(
        lambda n: f"{n / total:.2%}" if total else "0.00%")
    missing_rows = int(df.isna().any(axis=1).sum())
    record_stats = {
        "总记录数": total,
        "含缺失值记录数": missing_rows,
        "完整记录数": total - missing_rows,
        "含缺失值记录比例": f"{missing_rows / total:.2%}" if total else "0.00%",
    }
    return field_df, record_stats


def drop_missing(df, columns=None, how="any"):
    """Delete records with missing values in the given columns (all columns if None)."""
    if how not in ("any", "all"):
        raise ValueError("删除方式仅支持 any 或 all。")
    if columns:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: mean | median | mode | zero | ffill | bfill | constant:<value>
    Returns a new DataFrame with the column filled.
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    method_name, _, constant = str(method).partition(":")
    if method_name not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")

    if method_name == "mean":
        _require_numeric(df, column)
        result[column] = series.fillna(series.mean())
    elif method_name == "median":
        _require_numeric(df, column)
        result[column] = series.fillna(series.median())
    elif method_name == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 {column} 没有可用的众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method_name == "zero":
        _require_numeric(df, column)
        result[column] = series.fillna(0)
    elif method_name == "ffill":
        result[column] = series.ffill()
    elif method_name == "bfill":
        result[column] = series.bfill()
    elif method_name == "constant":
        if constant == "":
            raise ValueError("常量填充需要指定填充值，格式为 constant:值。")
        if pd.api.types.is_numeric_dtype(series):
            try:
                value = float(constant)
            except ValueError as exc:
                raise ValueError("数值字段的填充常量必须是数字。") from exc
            result[column] = series.fillna(value)
        else:
            result[column] = series.fillna(constant)
    return result


# ---------------------------------------------------------------- outliers

def handle_outliers(df, column, detect="iqr", action="mark", threshold=3.0):
    """Detect outliers (iqr or zscore) and mark, replace (with median) or remove them."""
    _require_numeric(df, column)
    if detect == "iqr":
        mask = analysis.iqr_mask(df, column)
    elif detect == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        mask = analysis.zscore_mask(df, column, threshold)
    else:
        raise ValueError("异常值检测方法仅支持 iqr 或 zscore。")

    if action == "mark":
        result = df.copy()
        result[f"{column}_是否异常"] = mask.values
        return result
    if action == "remove":
        return df.loc[~mask].reset_index(drop=True)
    if action == "replace":
        result = df.copy()
        values = pd.to_numeric(df[column], errors="coerce").astype(float)
        median = float(values.median())
        result[column] = values
        result.loc[mask, column] = median
        return result
    raise ValueError("异常值处理方式仅支持 mark、replace 或 remove。")


def normalize_zscore(df, column, new_column=None):
    """Add a Z-score standardized column (x - mean) / std."""
    _require_numeric(df, column)
    result = df.copy()
    name = new_column or f"{column}_zscore"
    result[name] = analysis.zscore_series(df[column])
    return result


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df, key_column, value_column, column_field=None, connector=",",
                  prefix="", suffix=""):
    """Aggregate values per key into one row.

    Without column_field: one row per key, values joined by connector.
    With column_field: pivot so that each distinct column_field value becomes a column.
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if column_field is not None:
        _check_column(df, column_field)

    def join_values(values):
        items = [str(v) for v in values if pd.notna(v)]
        return f"{prefix}{connector.join(items)}{suffix}"

    if column_field is None:
        return df.groupby(key_column, sort=False)[value_column].agg(join_values).reset_index()

    grouped = df.groupby([key_column, column_field], sort=False)[value_column].agg(join_values)
    wide = grouped.unstack(column_field).fillna("")
    wide.columns = [str(c) for c in wide.columns]
    return wide.reset_index()


def detect_delimiter(series):
    """Automatically recognise the most common delimiter among comma, semicolon, Tab and space."""
    sample = series.dropna().astype(str).head(200)
    if sample.empty:
        return ","
    best, best_score = ",", -1.0
    for delim in [",", ";", "\t", " "]:
        if delim == " ":
            hits = sample.str.contains(r"\s", regex=True)
        else:
            hits = sample.str.contains(delim, regex=False)
        score = float(hits.mean())
        if score > best_score:
            best, best_score = delim, score
    return best if best_score > 0 else ","


def _split_text(text, delim):
    if delim == " ":
        parts = re.split(r"\s+", text.strip())
    else:
        parts = text.split(delim)
    return [p.strip() for p in parts if p.strip()]


def _is_number(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def _format_token(token, prefix, suffix, quote_char, quote_mode):
    text = token
    if quote_char and quote_mode != "none":
        if quote_mode == "all" or (quote_mode == "minimal" and not _is_number(text)):
            text = f"{quote_char}{text}{quote_char}"
    return f"{prefix}{text}{suffix}"


def column_to_row(df, column, delimiter="auto", prefix="", suffix="",
                  quote_char="", quote_mode="none"):
    """Split a column's delimited text into separate rows.

    delimiter: "auto" (automatic detection), ",", ";", " " or "\\t".
    quote_char: "", '"' or "'". quote_mode: none | all | minimal (quote non-numeric only).
    """
    _check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("文本标记模式仅支持 none、all 或 minimal。")
    if quote_char not in QUOTE_CHARS:
        raise ValueError("文本标记字符仅支持双引号、单引号或不标记。")
    if delimiter in (None, "", "auto"):
        delim = detect_delimiter(df[column])
    else:
        delim = delimiter

    def expand(value):
        if pd.isna(value):
            return []
        tokens = _split_text(str(value), delim)
        return [_format_token(t, prefix, suffix, quote_char, quote_mode) for t in tokens]

    result = df.copy()
    result[column] = df[column].apply(expand).astype(object)
    result = result.explode(column)
    result = result[result[column].notna()].reset_index(drop=True)
    return result


# ---------------------------------------------------------------- formatting

def apply_value_mapping(df, column, mapping):
    """Replace enumerated values using a key-value mapping; unmapped values are kept."""
    _check_column(df, column)
    result = df.copy()
    result[column] = df[column].apply(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v)
    return result


def load_mapping_file(path):
    """Load a mapping table (CSV or Excel). First column: original value; second column: new value."""
    path = path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 CSV 或 Excel 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：原值与新值。")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def format_numeric(df, column, mode="fixed", decimals=2):
    """Numerical formatting: fixed decimals, percentage or scientific notation."""
    _check_column(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式仅支持 fixed、percent 或 scientific。")
    if not 0 <= int(decimals) <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    decimals = int(decimals)
    values = pd.to_numeric(df[column], errors="coerce")
    result = df.copy()
    if mode == "fixed":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
    else:
        result[column] = values.map(
            lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return result


def standardize_dates(df, column, fmt="ISO"):
    """Standardize dates. fmt: ISO, ISO_DATETIME, or a custom strftime pattern."""
    _check_column(df, column)
    out_fmt = DATE_FORMATS.get(fmt, fmt)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(out_fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def process_strings(df, column, mode="strip"):
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式不支持该选项。")

    def transform(text):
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
        return re.sub(r"[^\w\u4e00-\u9fff]", "", text)

    result = df.copy()
    result[column] = df[column].apply(
        lambda v: transform(str(v)) if pd.notna(v) else v)
    return result


OPERATIONS = {
    "mapping": apply_value_mapping,
    "numeric": format_numeric,
    "date": standardize_dates,
    "string": process_strings,
}


def apply_format_rules(df, rules):
    """Apply recorded formatting rules in order. Each rule: {"op": str, "params": dict}."""
    result = df
    for rule in rules:
        func = OPERATIONS.get(rule["op"])
        if func is None:
            raise ValueError(f"未知的格式化操作：{rule['op']}")
        result = func(result, **rule["params"])
    return result
