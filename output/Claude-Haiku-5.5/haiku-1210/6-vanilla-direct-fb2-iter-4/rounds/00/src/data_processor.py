"""Data format operations (row/column transformation, formatting),
missing value handling and outlier processing."""

import os
import re
import warnings

import numpy as np
import pandas as pd

from analysis import iqr_bounds, zscore_series

DELIMITER_CANDIDATES = [",", ";", " ", "\t"]
TEXT_MARKS = {"none": "", "single": "'", "double": '"'}
NUMBER_MODES = ("decimal", "percent", "scientific")


def _filter_special(text):
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", text)


STRING_MODES = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "trim": str.strip,
    "remove_spaces": lambda text: re.sub(r"\s+", "", text),
    "filter_special": _filter_special,
}


def _check_dataframe(df):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型")


def _check_column(df, column):
    _check_dataframe(df)
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _is_numeric(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _check_numeric(df, column):
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段")


def _norm_key(value):
    """Normalize a mapping key so that 1.0, 1 and '1' are treated alike."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def _parse_custom_value(raw, series):
    if raw == "":
        raise ValueError("自定义填充值不能为空")
    if _is_numeric(series):
        try:
            return float(raw)
        except ValueError:
            raise ValueError(f"数值型字段的自定义填充值必须是数字：{raw}") from None
    if pd.api.types.is_datetime64_any_dtype(series):
        try:
            return pd.Timestamp(raw)
        except (ValueError, TypeError):
            raise ValueError(f"日期型字段的自定义填充值格式无效：{raw}") from None
    return raw


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: "mean", "median", "mode" or "custom:<value>".
    Returns the filled DataFrame (a new object).
    """
    _check_column(df, column)
    if not isinstance(method, str) or not method.strip():
        raise ValueError("填充方式不能为空")
    text = method.strip()
    lowered = text.lower()
    result = df.copy()
    series = result[column]
    if lowered in ("mean", "median"):
        if not _is_numeric(series):
            raise ValueError("均值/中位数填充仅适用于数值型字段")
        value = series.mean() if lowered == "mean" else series.median()
        if pd.isna(value):
            raise ValueError("该字段没有有效数值，无法计算填充值")
    elif lowered == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数")
        value = modes.iloc[0]
    elif lowered.startswith("custom:"):
        value = _parse_custom_value(text[len("custom:"):].strip(), series)
    else:
        raise ValueError(f"不支持的填充方式：{method}")
    result[column] = series.fillna(value)
    return result


def missing_statistics(df):
    """Return (field-level table, record-level dict) of missing value statistics."""
    _check_dataframe(df)
    total = len(df)
    missing = df.isna().sum().values
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": [int(v) for v in missing],
        "缺失比例(%)": [round(int(v) / total * 100, 2) if total else 0.0 for v in missing],
    })
    rows_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    record_stats = {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "含缺失值记录比例(%)": round(rows_with_missing / total * 100, 2) if total else 0.0,
    }
    return field_stats, record_stats


def delete_missing(df, columns=None):
    """Delete records containing missing values in the given columns (all columns if None)."""
    _check_dataframe(df)
    if columns:
        for column in columns:
            _check_column(df, column)
        return df.dropna(subset=list(columns)).copy()
    return df.dropna().copy()


# ---------------------------------------------------------------------------
# Row / column transformation
# ---------------------------------------------------------------------------

def rows_to_columns(df, key_columns, value_column, connector=",", prefix="", suffix=""):
    """Row-to-column conversion: group by key columns and join the values of
    value_column with connector. Each value gets prefix/suffix applied."""
    _check_dataframe(df)
    keys = list(key_columns)
    if not keys:
        raise ValueError("请至少选择一个聚合关键字段")
    for key in keys:
        _check_column(df, key)
    _check_column(df, value_column)
    if value_column in keys:
        raise ValueError("值字段不能同时作为聚合关键字段")
    work = df[keys + [value_column]].dropna(subset=[value_column]).copy()
    work[value_column] = work[value_column].map(lambda v: f"{prefix}{v}{suffix}")
    grouped = (
        work.groupby(keys, sort=False, dropna=False)[value_column]
        .agg(lambda s: str(connector).join(s.astype(str)))
        .reset_index()
    )
    return grouped


def detect_delimiter(series):
    """Automatically recognize the most frequent delimiter among comma/semicolon/space/Tab."""
    counts = {d: 0 for d in DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for delimiter in DELIMITER_CANDIDATES:
            counts[delimiter] += value.count(delimiter)
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        return ","
    return best


def columns_to_rows(df, column, delimiter=None, prefix="", suffix="", text_mark="none"):
    """Column-to-row conversion: split each cell by delimiter into separate rows.

    delimiter: None for automatic recognition, otherwise the delimiter character.
    text_mark: "none", "single" (single quote) or "double" (double quote).
    """
    _check_column(df, column)
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式必须是 none、single 或 double")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    mark = TEXT_MARKS[text_mark]

    def split_cell(value):
        if pd.isna(value):
            return [np.nan]
        parts = [p.strip() for p in str(value).split(delimiter)]
        parts = [p for p in parts if p != ""]
        if not parts:
            return [np.nan]
        return [f"{mark}{prefix}{p}{suffix}{mark}" for p in parts]

    result = df.copy()
    result[column] = result[column].map(split_cell)
    result = result.explode(column, ignore_index=True)
    return result


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def load_mapping_file(path):
    """Load a key-value mapping table (first column: original, second: new value)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=object)
    elif ext == ".csv":
        table = pd.read_csv(path, dtype=object, encoding="utf-8-sig")
    else:
        raise ValueError("映射文件仅支持 .xlsx、.xls 或 .csv 格式")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）")
    mapping = {}
    for old, new in table.iloc[:, :2].itertuples(index=False):
        if pd.isna(old):
            continue
        mapping[_norm_key(old)] = new
    if not mapping:
        raise ValueError("映射文件中没有有效的映射关系")
    return mapping


def enum_replace(df, column, mapping):
    """Replace enumerated values according to a key-value mapping dict."""
    _check_column(df, column)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("映射表不能为空")
    normalized = {_norm_key(k): v for k, v in mapping.items()}

    def replace(value):
        if pd.isna(value):
            return value
        return normalized.get(_norm_key(value), value)

    result = df.copy()
    result[column] = result[column].map(replace)
    return result


def format_numeric(df, column, decimals=2, mode="decimal"):
    """Numerical formatting: decimal places, percentage or scientific notation."""
    _check_numeric(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError("数值格式必须是 decimal、percent 或 scientific")
    if isinstance(decimals, bool) or not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须是 0-10 之间的整数")
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda x: np.nan if pd.isna(x) else f"{x * 100:.{decimals}f}%")
    else:
        result[column] = series.map(
            lambda x: np.nan if pd.isna(x) else f"{x:.{decimals}e}")
    return result


def date_standardize(df, column, fmt="%Y-%m-%d"):
    """Standardize date values to the given strftime format (ISO 8601 by default)."""
    _check_column(df, column)
    if not fmt:
        raise ValueError("日期格式不能为空")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    result[column] = parsed.dt.strftime(fmt)
    return result


def string_process(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效")
    func = STRING_MODES[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_format_rule(df, rule):
    """Apply one formatting rule dict to df."""
    kind = rule.get("type")
    if kind == "enum":
        return enum_replace(df, rule["column"], rule["mapping"])
    if kind == "number":
        return format_numeric(df, rule["column"], rule.get("decimals", 2), rule.get("mode", "decimal"))
    if kind == "date":
        return date_standardize(df, rule["column"], rule.get("format", "%Y-%m-%d"))
    if kind == "string":
        return string_process(df, rule["column"], rule["mode"])
    raise ValueError(f"未知的格式化规则类型：{kind}")


def apply_format_rules(df, rules):
    """Apply a sequence of formatting rules in order."""
    result = df
    for rule in rules:
        result = apply_format_rule(result, rule)
    return result


# ---------------------------------------------------------------------------
# Outliers
# ---------------------------------------------------------------------------

def zscore_normalize(df, column, new_column=None):
    """Add a Z-score normalized column (original column is kept)."""
    _check_numeric(df, column)
    name = new_column or f"{column}_zscore"
    result = df.copy()
    result[name] = zscore_series(result[column])
    return result


def handle_outliers(df, column, method="iqr", action="mark", threshold=3.0):
    """Mark or replace outliers.

    method: "iqr" or "zscore" (threshold required, must be > 0).
    action: "mark" (adds a boolean marker column) or "replace"
            (IQR: clip to bounds; Z-score: replace with median).
    Returns (new_df, outlier_count).
    """
    _check_numeric(df, column)
    series = df[column]
    result = df.copy()
    if method == "iqr":
        lower, upper = iqr_bounds(series)
        mask = (series < lower) | (series > upper)
    elif method == "zscore":
        try:
            threshold = float(threshold)
        except (TypeError, ValueError):
            raise ValueError("Z-score 阈值必须是数字")
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0")
        mask = zscore_series(series).abs() > threshold
    else:
        raise ValueError("异常检测方法必须是 iqr 或 zscore")
    mask = mask.fillna(False).astype(bool)
    count = int(mask.sum())

    if action == "mark":
        result[f"{column}_是否异常"] = mask.values
    elif action == "replace":
        if method == "iqr":
            result[column] = series.clip(lower, upper)
        else:
            result.loc[mask.values, column] = series.median()
    else:
        raise ValueError("处理方式必须是 mark 或 replace")
    return result, count
