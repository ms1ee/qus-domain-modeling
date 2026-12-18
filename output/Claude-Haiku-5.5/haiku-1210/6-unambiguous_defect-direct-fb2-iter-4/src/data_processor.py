"""Data cleaning and formatting: missing values, Z-score, outlier handling,
enumerated value mapping, numeric / date / string formatting."""
import re
import warnings

import pandas as pd

from analysis import check_column, iqr_bounds, require_numeric
from io_utils import load_table

FILL_METHODS = {
    "mean": "均值填充",
    "median": "中位数填充",
    "mode": "众数填充",
    "ffill": "前向填充",
    "bfill": "后向填充",
    "zero": "填充为0",
    "unknown": "填充为“未知”",
}
OUTLIER_ACTIONS = {
    "mark": "标记异常值",
    "median": "用中位数替换",
    "clip": "截断至IQR边界",
}
NUMBER_FORMATS = {"fixed": "定点小数", "percent": "百分比", "scientific": "科学计数法"}
STRING_MODES = {
    "upper": "转为大写",
    "lower": "转为小写",
    "title": "首字母大写",
    "trim": "去除首尾空格并合并中间空格",
    "remove_spaces": "去除所有空格",
    "remove_special": "过滤特殊字符",
}
DATE_FORMATS = {
    "iso_date": "%Y-%m-%d",
    "iso_datetime": "%Y-%m-%dT%H:%M:%S",
}


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df, column, method):
    """Fill missing values of `column` with the given method. Returns a new DataFrame.

    method: mean | median | mode | ffill | bfill | zero | unknown
    """
    check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    result = df.copy()
    series = df[column]
    if method in ("mean", "median", "zero"):
        require_numeric(df, column)
    if method == "mean":
        result[column] = series.fillna(series.mean())
    elif method == "median":
        result[column] = series.fillna(series.median())
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用于填充的众数（全部为缺失值）。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "unknown":
        result[column] = series.astype(object).where(series.notna(), "未知")
    return result


def missing_by_field(df):
    """Missing count and proportion for each field."""
    total = len(df)
    missing = df.isna().sum()
    return pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": missing.values.astype(int),
        "缺失比例": (missing.values / total) if total else 0.0,
    })


def missing_by_record(df):
    """Distribution of records by number of missing fields."""
    total = len(df)
    counts = df.isna().sum(axis=1).value_counts().sort_index()
    table = pd.DataFrame({
        "缺失字段数": counts.index.astype(int),
        "记录数": counts.values.astype(int),
    })
    table["占比"] = table["记录数"] / total if total else 0.0
    return table


def delete_missing(df, columns=None, how="any"):
    """Delete records with missing values in the given columns (all columns if None)."""
    if how not in ("any", "all"):
        raise ValueError("删除规则仅支持 any 或 all。")
    if columns:
        for col in columns:
            check_column(df, col)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


# ---------------------------------------------------------------- Z-score / outliers

def zscore_normalize(df, column, threshold=3.0):
    """Add Z-score column and an outlier flag where |z| > threshold."""
    require_numeric(df, column)
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为0或样本量不足，无法计算Z-score。")
    z = (series - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = z
    result[f"{column}_zscore异常"] = z.abs() > threshold
    return result


def handle_outliers(df, column, action="mark"):
    """Handle IQR outliers: mark | median (replace with median) | clip (winsorize to IQR bounds)."""
    require_numeric(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    series = df[column]
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "median":
        result.loc[mask, column] = series.median()
    elif action == "clip":
        result[column] = series.clip(lower, upper)
    return result


# ---------------------------------------------------------------- enumerated mapping

def parse_mapping_text(text):
    """Parse 'a=b;c=d' (also accepts Chinese separators) into a dict."""
    mapping = {}
    for item in re.split(r"[;；]", text):
        item = item.strip()
        if not item:
            continue
        if "=" in item:
            old, new = item.split("=", 1)
        elif "＝" in item:
            old, new = item.split("＝", 1)
        else:
            raise ValueError(f"映射格式错误：'{item}'，应为 原值=新值。")
        mapping[old.strip()] = new.strip()
    if not mapping:
        raise ValueError("未解析到任何映射关系。")
    return mapping


def load_mapping(path):
    """Load a mapping table: first column original value, second column new value."""
    table = load_table(path)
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


def _lookup_key(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def enum_replace(df, column, mapping):
    """Replace enumerated values using a mapping dict (matched by string representation)."""
    check_column(df, column)
    if not mapping:
        raise ValueError("映射关系为空。")
    result = df.copy()
    result[column] = df[column].map(
        lambda v: mapping.get(_lookup_key(v), v) if pd.notna(v) else v
    )
    return result


# ---------------------------------------------------------------- formatting

def format_numeric(df, column, decimals=2, mode="fixed"):
    """Format numeric column as text: fixed decimals, percentage or scientific notation."""
    require_numeric(df, column)
    if mode not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数。")

    def _fmt(value):
        if pd.isna(value):
            return None
        if mode == "fixed":
            return f"{value:.{decimals}f}"
        if mode == "percent":
            return f"{value * 100:.{decimals}f}%"
        return f"{value:.{decimals}e}"

    result = df.copy()
    result[column] = df[column].map(_fmt)
    return result


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """Convert a date column to a unified string format. Unparseable values are kept as is."""
    check_column(df, column)
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")

    def _transform(text):
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "trim":
            return re.sub(r"\s+", " ", text).strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)  # remove_special

    result = df.copy()
    result[column] = df[column].map(lambda v: _transform(str(v)) if pd.notna(v) else v)
    return result
