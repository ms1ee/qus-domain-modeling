"""Data format operations and cleaning transforms.

Every function returns a new DataFrame and never modifies the input in place.
"""
import re
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from src.analysis import iqr_bounds, most_frequent_value

QUOTE_MODES = {"single": "'", "double": '"', "none": ""}
STRING_MODES = ("upper", "lower", "title", "trim", "nospace", "filter")
NUMERIC_MODES = ("decimal", "percent", "scientific")
OUTLIER_STRATEGIES = ("clip", "median", "nan")
MARK_SUFFIX = "_异常标记"
ZSCORE_SUFFIX = "_Z分数"
ZFLAG_SUFFIX = "_Z异常标记"


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _check_numeric(df, column):
    _check_column(df, column)
    series = df[column]
    if not is_numeric_dtype(series) or is_bool_dtype(series):
        raise ValueError(f"字段“{column}”不是数值型字段")


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    ``method`` is one of:
      - "mean", "median" (numerical fields only)
      - "mode" (most frequent value; applies to any field type)
      - a numeric string/value used as a custom fill value (numerical fields only)
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    key = str(method).strip().lower()
    if key == "mode":
        value = most_frequent_value(series)
        if value is None:
            raise ValueError("无法计算众数（该列可能全部缺失）")
        result[column] = series.fillna(value)
        return result

    _check_numeric(df, column)
    if key == "mean":
        value = series.mean()
    elif key == "median":
        value = series.median()
    else:
        try:
            value = float(method)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"不支持的填充方式：{method}") from exc
    if pd.isna(value):
        raise ValueError("无法计算填充值（该列可能全部缺失）")
    result[column] = series.fillna(value)
    return result


def delete_missing_records(df, columns=None):
    """Delete records containing missing values (in given columns or in any column)."""
    if columns:
        for col in columns:
            _check_column(df, col)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


# ---------------------------------------------------------------- reshape

def row_to_column(df, key_column, value_column, delimiter=",",
                  connector="", prefix="", suffix=""):
    """Aggregate ``value_column`` per ``key_column``.

    Each value becomes ``prefix + value + suffix``; consecutive items are joined
    by ``connector + delimiter`` (connector is an optional intermediate string).
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同")
    out_col = f"{value_column}_合并"
    joiner = f"{connector}{delimiter}"
    grouped = df.dropna(subset=[key_column]).groupby(key_column, sort=False)[value_column]
    records = []
    for key, series in grouped:
        items = [f"{prefix}{v}{suffix}" for v in series if not pd.isna(v)]
        records.append({key_column: key, out_col: joiner.join(items)})
    return pd.DataFrame(records, columns=[key_column, out_col])


def column_to_row(df, columns, mode="row", quote="none", prefix="", suffix=""):
    """Column-to-row conversion.

    mode="row": each row's selected columns are merged into one text cell,
                joined by a comma, with optional text marking (quote).
    mode="melt": wide-to-long conversion (selected columns become rows).
    """
    if not columns:
        raise ValueError("请至少选择一个字段")
    for col in columns:
        _check_column(df, col)
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记方式仅支持 single、double 或 none")
    if mode == "melt":
        id_vars = [c for c in df.columns if c not in columns]
        return pd.melt(df, id_vars=id_vars, value_vars=list(columns),
                       var_name="字段", value_name="值")
    if mode == "row":
        mark = QUOTE_MODES[quote]

        def join_row(row):
            parts = []
            for col in columns:
                value = row[col]
                text = "" if pd.isna(value) else str(value)
                parts.append(f"{prefix}{mark}{text}{mark}{suffix}")
            return ",".join(parts)

        texts = df[list(columns)].apply(join_row, axis=1) if len(df) else pd.Series([], dtype=object)
        return pd.DataFrame({"行文本": texts.values})
    raise ValueError("转换模式仅支持 row 或 melt")


# ---------------------------------------------------------------- formatting

def parse_mapping_text(text):
    """Parse 'a=1,b=2' (comma or Chinese comma separated) into a dict."""
    mapping = {}
    for part in re.split(r"[,，]", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射项格式错误：“{part}”，应为 原值=新值")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的原值不能为空")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射关系不能为空")
    return mapping


def map_values(df, column, mapping):
    """Replace enumerated values using a mapping dict (keys compared as strings)."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射关系不能为空")
    result = df.copy()

    def replace(value):
        if pd.isna(value):
            return value
        key = str(value)
        return mapping[key] if key in mapping else value

    result[column] = result[column].map(replace)
    return result


def format_numeric(df, column, decimals=2, mode="decimal"):
    """Numerical formatting: decimal places, percentage or scientific notation."""
    _check_numeric(df, column)
    if not isinstance(decimals, int) or decimals < 0 or decimals > 15:
        raise ValueError("小数位数必须为 0-15 之间的整数")
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式仅支持 decimal、percent 或 scientific")
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: None if pd.isna(v) else f"{v * 100:.{decimals}f}%")
    else:
        result[column] = series.map(
            lambda v: None if pd.isna(v) else f"{v:.{decimals}e}")
    return result


def standardize_dates(df, column, input_format=None):
    """Standardize dates to ISO 8601 (YYYY-MM-DD). Unparseable values are kept."""
    _check_column(df, column)
    result = df.copy()
    source = result[column]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if input_format:
                parsed = pd.to_datetime(source, format=input_format, errors="coerce")
            else:
                parsed = pd.to_datetime(source, errors="coerce")
    except (ValueError, TypeError) as exc:
        raise ValueError(f"日期解析失败：{exc}") from exc
    ok = parsed.notna()
    output = source.astype(object).copy()
    output[ok] = parsed[ok].dt.strftime("%Y-%m-%d")
    result[column] = output
    return result


def process_strings(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效")

    def apply(value):
        if not isinstance(value, str):
            return value
        if mode == "upper":
            return value.upper()
        if mode == "lower":
            return value.lower()
        if mode == "title":
            return value.title()
        if mode == "trim":
            return value.strip()
        if mode == "nospace":
            return re.sub(r"\s+", "", value)
        return re.sub(r"[^\w\s]", "", value)  # filter

    result = df.copy()
    result[column] = result[column].map(apply)
    return result


def apply_format_rules(df, rules):
    """Apply stored formatting rules (used during export)."""
    result = df.copy()
    for rule in rules:
        rule_type = rule["type"]
        column = rule["column"]
        params = rule.get("params", {})
        if column not in result.columns:
            continue
        if rule_type == "mapping":
            result = map_values(result, column, params["mapping"])
        elif rule_type == "numeric":
            result = format_numeric(result, column, params["decimals"], params["mode"])
        elif rule_type == "date":
            result = standardize_dates(result, column, params.get("input_format"))
        elif rule_type == "string":
            result = process_strings(result, column, params["mode"])
        else:
            raise ValueError(f"未知的格式规则类型：{rule_type}")
    return result


# ---------------------------------------------------------------- outliers

def mark_outliers_iqr(df, column):
    """Add a boolean column marking IQR outliers."""
    _check_numeric(df, column)
    series = df[column]
    lower, upper, _, _, _ = iqr_bounds(series)
    result = df.copy()
    result[f"{column}{MARK_SUFFIX}"] = (series < lower) | (series > upper)
    return result


def replace_outliers_iqr(df, column, strategy="clip"):
    """Replace IQR outliers: clip to bounds, replace with median, or set missing."""
    _check_numeric(df, column)
    if strategy not in OUTLIER_STRATEGIES:
        raise ValueError("替换策略仅支持 clip、median 或 nan")
    series = df[column]
    lower, upper, _, _, _ = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    result = df.copy()
    if strategy == "clip":
        result[column] = series.clip(lower=lower, upper=upper)
    elif strategy == "median":
        result[column] = series.mask(mask, series.median())
    else:
        result[column] = series.mask(mask)
    return result


def zscore_normalize(df, column, threshold):
    """Z-score normalization; marks values whose |z| exceeds the threshold."""
    _check_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0")
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std(ddof=0)
    if std and not pd.isna(std):
        z = (series - mean) / std
    else:
        z = series * 0.0
    result = df.copy()
    result[f"{column}{ZSCORE_SUFFIX}"] = z.round(4)
    result[f"{column}{ZFLAG_SUFFIX}"] = z.abs() > threshold
    return result
