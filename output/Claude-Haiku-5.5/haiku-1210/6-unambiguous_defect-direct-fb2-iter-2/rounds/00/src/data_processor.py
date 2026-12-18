"""Data format operations, missing value handling, outlier handling and formatting rules."""

import re
import warnings

import numpy as np
import pandas as pd

from analysis import check_column, outlier_bounds, outlier_mask, to_numeric_series

FILL_METHODS = {
    "mean": "均值填充",
    "median": "中位数填充",
    "mode": "众数填充",
    "zero": "填充为0",
    "ffill": "前向填充",
    "bfill": "后向填充",
    "unknown": "填充为“未知”",
}
OUTLIER_ACTIONS = ("mark", "replace", "remove")
STRING_MODES = ("upper", "lower", "title", "remove_spaces", "filter_special", "trim")
QUOTE_MODES = ("none", "double", "single", "as_needed")
NUMERIC_FORMAT_MODES = ("fixed", "percent", "scientific")
DATE_PRESETS = {"ISO8601": "%Y-%m-%d", "ISO8601_DATETIME": "%Y-%m-%dT%H:%M:%S"}
AUTO_SPLIT_PATTERN = r"[,，;；\t ]+"


# ---------------------------------------------------------------- missing values

def missing_statistics(df):
    """Return (field_df, record_df) describing missing values by field and by record."""
    total = len(df)
    missing = df.isna().sum()
    field_counts = missing.values.astype(int)
    field_ratio = field_counts / total if total else np.zeros(len(field_counts))
    field_df = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": field_counts,
        "缺失比例": field_ratio,
    })
    per_row = df.isna().sum(axis=1)
    counts = per_row.value_counts().sort_index()
    record_ratio = counts.values / total if total else np.zeros(len(counts))
    record_df = pd.DataFrame({
        "缺失字段数": counts.index.astype(int),
        "记录数": counts.values.astype(int),
        "占比": record_ratio,
    })
    return field_df, record_df


def delete_missing(df, columns=None, how="any"):
    """Drop records with missing values in the given columns (default: all columns)."""
    if how not in ("any", "all"):
        raise ValueError("删除规则无效。")
    if columns:
        for column in columns:
            check_column(df, column)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column using the given method; returns the filled DataFrame."""
    check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法 '{method}'。")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        numeric = to_numeric_series(series)
        if numeric.notna().sum() == 0:
            raise ValueError("该字段不是数值型，无法使用均值或中位数填充。")
        value = numeric.mean() if method == "mean" else numeric.median()
        if pd.api.types.is_numeric_dtype(series):
            result[column] = series.fillna(value)
        else:
            result[column] = numeric.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "unknown":
        result[column] = series.fillna("未知")
    return result


# ---------------------------------------------------------------- outliers

def handle_outliers(df, column, action, method="iqr", k=1.5, threshold=3.0):
    """Mark, replace (cap at bounds) or remove outlier records of a numerical column."""
    check_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    lower, upper = outlier_bounds(df, column, method, k, threshold)
    values = to_numeric_series(df[column])
    mask = outlier_mask(df, column, method, k, threshold)
    result = df.copy()
    if action == "mark":
        result[f"{column}_是否异常"] = mask.values
        return result
    if action == "replace":
        capped = values.copy()
        capped[mask & (values < lower)] = lower
        capped[mask & (values > upper)] = upper
        result[column] = capped.values
        return result
    return result[~mask.values].reset_index(drop=True)


# ---------------------------------------------------------------- format operations

def format_enum_replace(df, column, mapping):
    """Replace enumerated values using a key-value mapping."""
    check_column(df, column)
    str_map = {str(k).strip(): v for k, v in mapping.items()}

    def _replace(value):
        if pd.isna(value):
            return value
        return str_map.get(str(value).strip(), value)

    result = df.copy()
    result[column] = result[column].map(_replace)
    return result


def load_mapping_file(path):
    """Load a mapping table (first column: original value, second: new value)."""
    try:
        if path.lower().endswith(".csv"):
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        else:
            table = pd.read_excel(path, dtype=str)
    except FileNotFoundError as exc:
        raise ValueError("映射表文件不存在，请检查路径。") from exc
    except Exception as exc:
        raise ValueError(f"读取映射表失败：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值, 新值）。")
    keys = table.iloc[:, 0].astype(str).str.strip()
    values = table.iloc[:, 1]
    mapping = {}
    for key, value in zip(keys, values):
        if key and key != "nan":
            mapping[key] = value
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def format_numeric(df, column, decimals=2, mode="fixed"):
    """Numerical formatting: fixed decimals, percentage or scientific notation."""
    check_column(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式类型无效。")
    if not 0 <= int(decimals) <= 10:
        raise ValueError("小数位数应在 0 到 10 之间。")
    decimals = int(decimals)
    values = to_numeric_series(df[column])
    result = df.copy()
    if mode == "fixed":
        result[column] = values.round(decimals)
    elif mode == "percent":
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = values.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def format_date(df, column, fmt):
    """Standardise dates to ISO 8601 or a custom strftime pattern."""
    check_column(df, column)
    pattern = DATE_PRESETS.get(fmt, fmt)
    try:
        pd.Timestamp(2000, 1, 1).strftime(pattern)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{exc}") from exc
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    if original.notna().sum() > 0 and parsed.notna().sum() == 0:
        raise ValueError("该字段中没有可识别的日期值。")
    formatted = parsed.dt.strftime(pattern)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def _apply_string_mode(value, mode):
    if pd.isna(value):
        return value
    text = str(value)
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff_]", "", text)
    if mode == "trim":
        return re.sub(r"\s+", " ", text).strip()
    return text


def format_string(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    result = df.copy()
    result[column] = result[column].map(lambda v: _apply_string_mode(v, mode))
    return result


def quote_text(text, mode="none"):
    """Text marking: wrap text in quotes according to the selected mode."""
    text = str(text)
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "as_needed" and re.search(r"[,，;；\s\"']", text):
        return '"' + text.replace('"', '""') + '"'
    return text


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df, key, value_cols, mode="expand", connector=",", prefix="", suffix=""):
    """Row-to-column conversion grouped by an aggregation key.

    mode 'expand': each value column is expanded into 字段_1, 字段_2 ... columns.
    mode 'join': values of each group are joined into one string per value column.
    """
    check_column(df, key)
    if not value_cols:
        raise ValueError("请至少选择一个值字段。")
    for column in value_cols:
        check_column(df, column)
    if key in value_cols:
        raise ValueError("聚合键字段不能同时作为值字段。")
    work = df[[key] + list(value_cols)].dropna(subset=[key])

    if mode == "join":
        def _join(series):
            return connector.join(prefix + str(v) + suffix for v in series.dropna())
        return work.groupby(key, sort=False).agg({c: _join for c in value_cols}).reset_index()

    if mode != "expand":
        raise ValueError("行转列模式无效。")
    work = work.reset_index(drop=True)
    work["_seq"] = work.groupby(key, sort=False).cumcount() + 1
    max_seq = int(work["_seq"].max()) if len(work) else 0
    frames = []
    for column in value_cols:
        part = work[[key, "_seq", column]].rename(columns={column: "_value"}).copy()
        part["_col"] = str(column) + "_" + part["_seq"].astype(str)
        frames.append(part[[key, "_col", "_value"]])
    long = pd.concat(frames, ignore_index=True)
    wide = long.pivot(index=key, columns="_col", values="_value")
    ordered = [f"{column}_{i}" for i in range(1, max_seq + 1) for column in value_cols]
    wide = wide.reindex(columns=ordered)
    wide.columns.name = None
    return wide.reset_index()


def column_to_row(df, column, delimiter=None, prefix="", suffix="", quote_mode="none"):
    """Column-to-row conversion: split each cell by delimiter into separate rows.

    delimiter None means automatic recognition of comma, semicolon, space and Tab.
    """
    check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("文本标记模式无效。")
    if delimiter is None:
        pattern = AUTO_SPLIT_PATTERN
    elif delimiter == " ":
        pattern = r" +"
    else:
        pattern = re.escape(delimiter)

    def _split(value):
        if pd.isna(value):
            return []
        return [p.strip() for p in re.split(pattern, str(value)) if p.strip()]

    work = df.copy()
    work["_items"] = work[column].map(_split)
    exploded = work.explode("_items")
    exploded = exploded[exploded["_items"].notna()].copy()
    exploded[column] = exploded["_items"].map(
        lambda t: prefix + quote_text(t, quote_mode) + suffix)
    return exploded.drop(columns=["_items"]).reset_index(drop=True)


def text_join(df, column, connector=",", prefix="", suffix="", quote_mode="none"):
    """Row-by-row text mode: join the column values into one string using the connector."""
    check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("文本标记模式无效。")
    values = df[column].dropna().map(
        lambda v: prefix + quote_text(str(v), quote_mode) + suffix)
    return connector.join(values.tolist())


# ---------------------------------------------------------------- formatting rules

def apply_rule(df, rule):
    """Apply a single formatting rule dict to a DataFrame."""
    kind = rule["type"]
    column = rule["column"]
    params = rule.get("params", {})
    if kind == "enum":
        return format_enum_replace(df, column, params["mapping"])
    if kind == "numeric":
        return format_numeric(df, column, params.get("decimals", 2), params.get("mode", "fixed"))
    if kind == "date":
        return format_date(df, column, params.get("fmt", "ISO8601"))
    if kind == "string":
        return format_string(df, column, params.get("mode", "trim"))
    raise ValueError("未知的格式规则类型。")


def apply_format_rules(df, rules):
    """Apply all rules in order."""
    result = df
    for rule in rules or []:
        result = apply_rule(result, rule)
    return result


def describe_rule(rule):
    """Human-readable description of a formatting rule."""
    kind = rule["type"]
    column = rule["column"]
    params = rule.get("params", {})
    if kind == "enum":
        return f"枚举替换：字段 '{column}'，映射 {len(params.get('mapping', {}))} 条"
    if kind == "numeric":
        names = {"fixed": "小数位保留", "percent": "百分比", "scientific": "科学计数法"}
        return (f"数值格式化：字段 '{column}'，{names.get(params.get('mode'), '')}，"
                f"{params.get('decimals', 2)} 位小数")
    if kind == "date":
        return f"日期标准化：字段 '{column}'，格式 {params.get('fmt')}"
    if kind == "string":
        return f"字符串处理：字段 '{column}'，模式 {params.get('mode')}"
    return f"未知规则：{column}"
