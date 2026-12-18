"""Data format operations, missing-value handling and cleaning helpers."""
import os
import re
import warnings

import numpy as np
import pandas as pd

from . import analysis
from .data_io import is_numeric_series

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "remove_special")
QUOTE_MODES = {"none": "", "single": "'", "double": '"'}
OUTLIER_ACTIONS = ("nan", "median", "clip")


def outlier_flag_column(column):
    return f"{column}_是否异常"


def check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _require_numeric(df, column):
    check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


# ---------------------------------------------------------------------------
# Missing values
# ---------------------------------------------------------------------------

def handle_missing_values_fill(df, column, method):
    """Fill missing values of `column`.

    method: one of 'mean', 'median', 'mode', 'zero', 'ffill', 'bfill'.
    Returns a new DataFrame with the filled column.
    """
    check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法 '{method}'，可选: {', '.join(FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        _require_numeric(df, column)
        fill_value = series.mean() if method == "mean" else series.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    else:
        result[column] = series.bfill()
    return result


def delete_missing_rows(df, columns=None):
    """Delete rows with missing values in `columns` (all columns when None)."""
    if columns:
        for col in columns:
            check_column(df, col)
    return df.dropna(subset=columns).reset_index(drop=True)


def missing_statistics(df):
    """Return (field-level DataFrame, record-level summary dict)."""
    total = len(df)
    missing_counts = df.isna().sum().tolist()
    field_df = pd.DataFrame({
        "字段名": list(df.columns),
        "缺失数": [int(m) for m in missing_counts],
        "缺失比例": [round(int(m) / total, 4) if total else 0.0 for m in missing_counts],
    })
    rows_with_missing = int(df.isna().any(axis=1).sum())
    summary = {
        "总记录数": total,
        "含缺失记录数": rows_with_missing,
        "完整记录数": total - rows_with_missing,
        "记录缺失比例": round(rows_with_missing / total, 4) if total else 0.0,
    }
    return field_df, summary


# ---------------------------------------------------------------------------
# Outliers and normalisation
# ---------------------------------------------------------------------------

def mark_outliers(df, column):
    """Add a boolean column marking IQR outliers."""
    _require_numeric(df, column)
    result = df.copy()
    series = result[column]
    lower, upper = analysis.iqr_bounds(series)
    result[outlier_flag_column(column)] = (series < lower) | (series > upper)
    return result


def replace_outliers(df, column, method="clip"):
    """Replace IQR outliers. method: 'nan' (empty), 'median' (median of normal values), 'clip' (IQR bounds).

    Returns (new_df, number_of_replaced_values).
    """
    _require_numeric(df, column)
    if method not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式 '{method}'。")
    result = df.copy()
    series = result[column]
    lower, upper = analysis.iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    count = int(mask.sum())
    if method == "clip":
        result[column] = series.clip(lower=lower, upper=upper)
    elif method == "nan":
        result[column] = series.astype(float).where(~mask, np.nan)
    else:
        median = series[~mask].median()
        result[column] = series.astype(float).where(~mask, median)
    return result, count


def zscore_normalize(df, column):
    """Add '<column>_zscore' = (x - mean) / std."""
    _require_numeric(df, column)
    series = df[column]
    mean = series.mean()
    std = series.std()
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或数据不足，无法进行Z-score标准化。")
    result = df.copy()
    result[f"{column}_zscore"] = (series - mean) / std
    return result


# ---------------------------------------------------------------------------
# Format operations
# ---------------------------------------------------------------------------

def map_enum_values(df, column, mapping, keep_unmapped=True):
    """Replace enumerated values using a {old: new} mapping."""
    check_column(df, column)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("映射表不能为空。")
    result = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        key = str(value).strip()
        if key in mapping:
            return mapping[key]
        return value if keep_unmapped else np.nan

    result[column] = result[column].map(convert)
    return result


def load_mapping_file(path):
    """Read a key-value mapping table (first column = original, second = new)."""
    if not os.path.isfile(path):
        raise ValueError("映射文件不存在。")
    if path.lower().endswith(".csv"):
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    else:
        table = pd.read_excel(path, dtype=str, engine="openpyxl")
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列：第一列为原值，第二列为新值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def format_numbers(df, column, decimals, mode):
    """Numeric formatting. mode: 'decimal' (rounded numbers), 'percent' or 'scientific' (text)."""
    _require_numeric(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError(f"不支持的数值格式 '{mode}'。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须是 0 到 10 之间的整数。")
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
    else:
        result[column] = series.map(
            lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return result


def standardize_dates(df, column, date_format):
    """Convert date values to a unified format. Unparseable values are kept unchanged."""
    check_column(df, column)
    result = df.copy()
    series = result[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df, column, mode):
    """String processing: case conversion, space removal, special-character filtering."""
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式 '{mode}'。")
    funcs = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "strip": lambda t: re.sub(r"\s+", " ", t).strip(),
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "remove_special": lambda t: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff\s]", "", t),
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(str(v)) if pd.notna(v) else v)
    return result


def aggregate_rows_to_column(df, key_column, value_column, delimiter=",", prefix="", suffix=""):
    """Row-to-column: rows sharing the same key are merged into one cell.

    Each value becomes prefix + value + suffix and values are joined with `delimiter`.
    """
    check_column(df, key_column)
    check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    out_col = f"{value_column}_合并"
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column] if pd.notna(v)]
        rows.append({key_column: key, out_col: delimiter.join(items)})
    return pd.DataFrame(rows, columns=[key_column, out_col])


def column_to_row_melt(df, id_columns, value_columns, var_name="字段", value_name="值"):
    """Column-to-row: unpivot value columns into 'field/value' rows."""
    if not value_columns:
        raise ValueError("请至少选择一个需要转为行的字段。")
    id_columns = list(id_columns) if id_columns else []
    for col in id_columns + list(value_columns):
        check_column(df, col)
    return df.melt(id_vars=id_columns or None, value_vars=list(value_columns),
                   var_name=var_name, value_name=value_name)


def row_by_row_text(df, columns, delimiter, connector, prefix, suffix, quote_mode):
    """Row-by-row mode: every row becomes one text string.

    Each field is written as  <field><connector><prefix><quoted value><suffix>,
    fields are joined with `delimiter`. quote_mode: 'none', 'single' or 'double'.
    """
    if not columns:
        raise ValueError("请至少选择一个参与转换的字段。")
    for col in columns:
        check_column(df, col)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("文本标记方式无效。")
    quote = QUOTE_MODES[quote_mode]
    texts = []
    for _, row in df[columns].iterrows():
        parts = []
        for col in columns:
            value = row[col]
            text = "" if pd.isna(value) else str(value)
            parts.append(f"{col}{connector}{prefix}{quote}{text}{quote}{suffix}")
        texts.append(delimiter.join(parts))
    return pd.DataFrame({"行号": range(1, len(texts) + 1), "转换结果": texts})


# ---------------------------------------------------------------------------
# Export format rules
# ---------------------------------------------------------------------------

def apply_format_rules(df, rules):
    """Apply a list of stored formatting rules (dicts) to a DataFrame copy."""
    result = df.copy()
    for rule in rules:
        column = rule["column"]
        if column not in result.columns:
            continue
        op = rule["op"]
        if op == "map":
            result = map_enum_values(result, column, rule["mapping"], rule.get("keep_unmapped", True))
        elif op == "number":
            result = format_numbers(result, column, rule["decimals"], rule["mode"])
        elif op == "date":
            result = standardize_dates(result, column, rule["format"])
        elif op == "string":
            result = process_strings(result, column, rule["mode"])
    return result


def describe_rule(rule):
    op = rule.get("op")
    if op == "map":
        return f"[替换] {rule['column']}: {len(rule['mapping'])} 条映射"
    if op == "number":
        return f"[数值] {rule['column']}: {rule['mode']}, 小数位={rule['decimals']}"
    if op == "date":
        return f"[日期] {rule['column']}: {rule['format']}"
    if op == "string":
        return f"[字符串] {rule['column']}: {rule['mode']}"
    return str(rule)
