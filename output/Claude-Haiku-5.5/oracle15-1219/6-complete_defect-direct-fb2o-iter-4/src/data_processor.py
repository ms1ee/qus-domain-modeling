"""Data format operations, missing value handling and transformation utilities."""
import os
import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

QUOTE_MARKS = {"single": "'", "double": '"', "none": ""}

_STRING_MODES = {
    "upper": lambda t: t.upper(),
    "lower": lambda t: t.lower(),
    "title": lambda t: t.title(),
    "trim": lambda t: t.strip(),
    "remove_space": lambda t: re.sub(r"\s+", "", t),
    "filter_special": lambda t: re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", t),
}


def _is_numeric(series):
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _require_numeric(df, column):
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def to_text(value):
    """Convert a cell value to a clean text representation."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _join_items(items, delimiter, connector):
    """Join items with delimiter; the connector is inserted before the last item."""
    if not items:
        return ""
    if len(items) == 1 or not connector:
        return delimiter.join(items)
    return delimiter.join(items[:-1]) + connector + items[-1]


# ---------------------------------------------------------------- missing values

def missing_value_stats(df):
    """Missing value statistics by field and by record."""
    total = len(df)
    if total == 0:
        raise ValueError("数据为空，无法统计缺失值。")
    missing_counts = df.isna().sum()
    by_field = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数量": missing_counts.values.astype(int),
        "缺失比例(%)": (missing_counts.values / total * 100).round(2),
    })
    row_missing = df.isna().any(axis=1)
    by_record = {
        "总记录数": total,
        "含缺失值记录数": int(row_missing.sum()),
        "含缺失值记录比例(%)": round(float(row_missing.mean() * 100), 2),
    }
    return {"by_field": by_field, "by_record": by_record}


def delete_missing_rows(df, columns=None):
    """Delete records containing missing values in the given columns (all columns if None)."""
    if columns:
        for col in columns:
            _check_column(df, col)
    result = df.dropna(subset=columns if columns else None).reset_index(drop=True)
    return result


def drop_columns_by_missing_ratio(df, ratio_percent):
    """Drop fields whose missing ratio (%) is greater than the threshold."""
    if not 0 <= ratio_percent <= 100:
        raise ValueError("缺失比例阈值必须在 0 到 100 之间。")
    ratios = df.isna().mean() * 100
    keep = [c for c in df.columns if ratios[c] <= ratio_percent]
    if not keep:
        raise ValueError("所有字段的缺失比例均超过阈值，无法保留任何字段。")
    return df[keep].copy()


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: 'mean', 'median', 'mode', 'zero', 'ffill', 'bfill' or 'constant:<value>'.
    Returns the filled DataFrame (a copy).
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    text = str(method).strip()
    key = text.lower()
    if key in ("mean", "median"):
        _require_numeric(df, column)
        fill_value = series.mean() if key == "mean" else series.median()
        if pd.isna(fill_value):
            raise ValueError(f"字段 '{column}' 没有有效数值，无法计算填充值。")
        result[column] = series.fillna(fill_value)
    elif key == "mode":
        valid = series.dropna()
        if valid.empty:
            raise ValueError(f"字段 '{column}' 全部为缺失值，无法计算众数。")
        result[column] = series.fillna(valid.mode().iloc[0])
    elif key == "zero":
        _require_numeric(df, column)
        result[column] = series.fillna(0)
    elif key == "ffill":
        result[column] = series.ffill()
    elif key == "bfill":
        result[column] = series.bfill()
    elif key.startswith("constant:"):
        raw = text.split(":", 1)[1].strip()
        if raw == "":
            raise ValueError("常数填充值不能为空。")
        value = raw
        if _is_numeric(series):
            try:
                value = float(raw)
            except ValueError:
                raise ValueError(f"字段 '{column}' 为数值型，填充值 '{raw}' 不是有效数字。")
        result[column] = series.fillna(value)
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    return result


# ---------------------------------------------------------------- transformations

def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """Aggregate values of value_column per key_column into one text cell per key."""
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    result_col = f"{value_column}_合并"
    working = df[[key_column, value_column]].dropna(subset=[key_column])
    rows = []
    for key, group in working.groupby(key_column, sort=False):
        items = [f"{prefix}{to_text(v)}{suffix}" for v in group[value_column].dropna().tolist()]
        rows.append({key_column: key, result_col: _join_items(items, delimiter, connector)})
    return pd.DataFrame(rows, columns=[key_column, result_col])


def column_to_row(df, columns, delimiter=",", connector="", prefix="", suffix="", quote="none"):
    """Row-by-row mode: combine the selected columns of each row into one text value.

    quote: 'single' (单引号), 'double' (双引号) or 'none' (无标记).
    Appends the result as a new column '行合并结果' and returns the DataFrame copy.
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for col in columns:
        _check_column(df, col)
    if quote not in QUOTE_MARKS:
        raise ValueError(f"不支持的文本标记方式：{quote}")
    mark = QUOTE_MARKS[quote]
    texts = []
    for values in df[columns].itertuples(index=False, name=None):
        items = [f"{prefix}{mark}{to_text(v)}{mark}{suffix}" for v in values if not pd.isna(v)]
        texts.append(_join_items(items, delimiter, connector))
    result = df.copy()
    result["行合并结果"] = texts
    return result


# ---------------------------------------------------------------- formatting

def replace_enum(df, column, mapping):
    """Replace enumerated values using a key-value mapping."""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射表为空。")
    lookup = {to_text(k).strip(): v for k, v in mapping.items()}
    result = df.copy()
    series = result[column]
    result[column] = series.map(
        lambda v: v if pd.isna(v) else lookup.get(to_text(v).strip(), v)
    )
    return result


def load_mapping(path):
    """Load a two-column mapping table (.xlsx/.xls/.csv): first column original, second new."""
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    lower = path.lower()
    try:
        if lower.endswith(".csv"):
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        elif lower.endswith((".xlsx", ".xls")):
            table = pd.read_excel(path, dtype=str)
        else:
            raise ValueError("映射表仅支持 .xlsx / .xls / .csv 格式。")
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f"读取映射表失败：{e}")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new)
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def format_numeric(df, column, decimals=2, mode="decimal"):
    """Format numeric values: decimal rounding, percentage or scientific notation."""
    _require_numeric(df, column)
    if not 0 <= int(decimals) <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    decimals = int(decimals)
    result = df.copy()
    series = result[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: "" if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    elif mode == "scientific":
        result[column] = series.map(
            lambda v: "" if pd.isna(v) else f"{v:.{decimals}e}"
        )
    else:
        raise ValueError(f"不支持的数值格式化方式：{mode}")
    return result


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """Standardize a date column to the given strftime format (invalid values become empty)."""
    _check_column(df, column)
    if "%" not in fmt:
        raise ValueError("日期格式必须包含 strftime 占位符，例如 %Y-%m-%d。")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    result[column] = parsed.dt.strftime(fmt)
    return result


def process_strings(df, column, mode):
    """String processing: upper/lower/title case, trimming, space removal, special character filter."""
    _check_column(df, column)
    if mode not in _STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")
    func = _STRING_MODES[mode]
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else func(str(v))
    )
    return result


def apply_format_rules(df, rules):
    """Apply a list of configured formatting rules to a copy of df."""
    result = df.copy()
    for rule in rules or []:
        kind = rule.get("type")
        column = rule.get("column")
        if kind == "enum":
            result = replace_enum(result, column, rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(result, column, rule.get("decimals", 2), rule.get("mode", "decimal"))
        elif kind == "date":
            result = standardize_dates(result, column, rule.get("fmt", "%Y-%m-%d"))
        elif kind == "string":
            result = process_strings(result, column, rule.get("mode", "trim"))
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return result
