"""Data formatting, missing value handling and content cleaning operations."""
import os
import re
import warnings

import numpy as np
import pandas as pd

from src.analysis import is_numeric_column, iqr_bounds

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero", "unknown")
NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip_spaces", "trim", "filter_special")
OUTLIER_METHODS = ("bound", "median", "nan", "remove")
DELETE_MODES = ("any", "all")
MAPPING_EXTENSIONS = (".xlsx", ".xls", ".csv")


def _require_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame")
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _require_numeric(df, column):
    _require_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段")


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: 'mean', 'median', 'mode', 'ffill', 'bfill', 'zero' (numeric only)
            or 'unknown' (categorical only, fills with the text '未知').
    Returns a new DataFrame; the input is not modified.
    """
    _require_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median", "zero") and not is_numeric_column(series):
        raise ValueError("该填充方式仅适用于数值字段")
    if method == "mean":
        result[column] = series.fillna(series.mean())
    elif method == "median":
        result[column] = series.fillna(series.median())
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if not modes.empty:
            result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "unknown":
        if is_numeric_column(series):
            raise ValueError("未知标记仅适用于分类字段")
        result[column] = series.astype(object).where(series.notna(), "未知")
    return result


def missing_statistics(df):
    """Missing value statistics by field and by record."""
    total = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append({
            "字段名": str(col),
            "缺失数": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    fields = pd.DataFrame(field_rows)
    with_missing = int(df.isna().any(axis=1).sum()) if len(df.columns) else 0
    records = {
        "总记录数": total,
        "含缺失值记录数": with_missing,
        "含缺失值记录比例(%)": round(with_missing / total * 100, 2) if total else 0.0,
        "完整记录数": total - with_missing,
    }
    return {"fields": fields, "records": records}


def delete_missing(df, mode="any", columns=None):
    """Delete records with missing values.

    mode 'any': drop rows having any missing value (in columns if given).
    mode 'all': drop rows where all (given) values are missing.
    """
    if mode not in DELETE_MODES:
        raise ValueError(f"不支持的删除方式：{mode}")
    subset = None
    if columns:
        for col in columns:
            _require_column(df, col)
        subset = list(columns)
    return df.dropna(subset=subset, how=mode).reset_index(drop=True)


# ---------------------------------------------------------------- formatting

def replace_enum(df, column, mapping):
    """Replace enumerated values using a key-value mapping."""
    _require_column(df, column)

    def convert(value):
        if _is_missing(value):
            return value
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            pass
        key = str(value).strip()
        return mapping.get(key, value)

    result = df.copy()
    result[column] = result[column].map(convert)
    return result


def load_mapping_file(path):
    """Load a mapping table: first column = original value, second = new value."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path)
    elif ext == ".csv":
        try:
            table = pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, encoding="gbk")
    else:
        raise ValueError(f"映射文件仅支持：{', '.join(MAPPING_EXTENSIONS)}")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：原值、新值")
    mapping = {}
    for old, new in table.iloc[:, :2].itertuples(index=False):
        if _is_missing(old):
            continue
        mapping[str(old).strip()] = new
    return mapping


def format_numeric(df, column, decimals=2, mode="decimal"):
    """Numeric formatting: decimal places, percentage or scientific notation."""
    _require_numeric(df, column)
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数应为 0 至 10 之间的整数")
    if mode not in NUMBER_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: f"{v * 100:.{decimals}f}%" if not _is_missing(v) else v)
    else:
        result[column] = series.map(
            lambda v: f"{v:.{decimals}e}" if not _is_missing(v) else v)
    return result


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """Standardize date values to the given format.

    Returns (new_df, failed_count) where failed_count is the number of
    non-empty values that could not be parsed (they become missing).
    """
    _require_column(df, column)
    result = df.copy()
    series = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if pd.api.types.is_datetime64_any_dtype(series):
            parsed = series
        else:
            parsed = pd.to_datetime(series, errors="coerce")
    failed = int((series.notna() & parsed.isna()).sum())
    result[column] = parsed.dt.strftime(date_format)
    return result, failed


def process_strings(df, column, mode="trim"):
    """String processing: case conversion, space removal, special character filtering."""
    _require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    funcs = {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "strip_spaces": lambda t: re.sub(r"\s+", "", t),
        "trim": lambda t: re.sub(r"\s+", " ", t).strip(),
        "filter_special": lambda t: re.sub(r"[^\w\s\u4e00-\u9fff]", "", t),
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


# ---------------------------------------------------------------- outliers / normalization

def mark_outliers(df, column, flag_column=None):
    """Add a boolean column marking IQR outliers."""
    _require_numeric(df, column)
    lower, upper, _, _, _ = iqr_bounds(df[column])
    flag = flag_column or f"{column}_异常标记"
    result = df.copy()
    values = result[column]
    result[flag] = (values < lower) | (values > upper)
    return result


def replace_outliers(df, column, method="bound"):
    """Handle IQR outliers.

    bound : clip to IQR bounds
    median: replace with median
    nan   : replace with missing value
    remove: delete outlier records
    """
    _require_numeric(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值处理方式：{method}")
    lower, upper, _, _, _ = iqr_bounds(df[column])
    result = df.copy()
    values = result[column].astype(float)
    mask = (values < lower) | (values > upper)
    if method == "remove":
        return result.loc[~mask].reset_index(drop=True)
    result[column] = values
    if method == "bound":
        result.loc[values < lower, column] = lower
        result.loc[values > upper, column] = upper
    elif method == "median":
        result.loc[mask, column] = values.median()
    else:
        result.loc[mask, column] = np.nan
    return result


def zscore_normalize(df, column, new_column=None):
    """Z-score normalization (population std). Adds a new column."""
    _require_numeric(df, column)
    result = df.copy()
    values = result[column].astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    name = new_column or f"{column}_zscore"
    if pd.isna(std) or std == 0:
        result[name] = np.where(values.isna(), np.nan, 0.0)
    else:
        result[name] = (values - mean) / std
    return result


# ---------------------------------------------------------------- rule application

def apply_format_rules(df, rules, skip_errors=False):
    """Apply configured formatting rules in order.

    Each rule is a dict with 'op' in {'enum', 'number', 'date', 'string'}
    and an 'column' key plus op-specific parameters.
    """
    result = df
    for rule in rules:
        op = rule.get("op")
        column = rule.get("column")
        try:
            if op == "enum":
                result = replace_enum(result, column, rule["mapping"])
            elif op == "number":
                result = format_numeric(result, column,
                                        rule.get("decimals", 2),
                                        rule.get("mode", "decimal"))
            elif op == "date":
                result, _ = standardize_dates(result, column,
                                              rule.get("date_format", "%Y-%m-%d"))
            elif op == "string":
                result = process_strings(result, column, rule.get("mode", "trim"))
            else:
                raise ValueError(f"未知的格式规则：{op}")
        except (KeyError, ValueError, TypeError):
            if not skip_errors:
                raise
    return result
