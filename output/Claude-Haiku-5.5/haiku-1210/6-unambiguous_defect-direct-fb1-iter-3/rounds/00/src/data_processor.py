"""Data format operations and content cleaning functions."""
import json
import os
import re
import warnings
from datetime import datetime
from typing import Dict, Optional, Sequence

import numpy as np
import pandas as pd

import analysis

FILL_METHODS = {
    "mean": "均值填充（数值型）",
    "median": "中位数填充（数值型）",
    "mode": "众数填充",
    "zero": "零值填充（数值型）",
    "ffill": "前向填充",
    "bfill": "后向填充",
}
DELIMITERS = {",": "逗号(,)", ";": "分号(;)", " ": "空格", "\t": "Tab制表符"}
QUOTE_MODES = {
    "none": "不加引号",
    "double": "全部加双引号",
    "single": "全部加单引号",
    "minimal": "仅含特殊字符时加双引号",
    "nonnumeric": "非数值项加双引号",
}
NUMBER_FORMAT_MODES = {
    "decimal": "保留指定小数位",
    "percent": "百分比",
    "scientific": "科学计数法",
}


def _trim_collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


STRING_MODES = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格并合并中间空格",
    "remove_spaces": "去除所有空白字符",
    "filter_special": "过滤特殊字符（保留字母、数字、下划线与中文）",
}
STRING_PROCESSORS = {
    "upper": str.upper,
    "lower": str.lower,
    "title": str.title,
    "trim": _trim_collapse,
    "remove_spaces": lambda t: re.sub(r"\s+", "", t),
    "filter_special": lambda t: re.sub(r"[^\w\u4e00-\u9fff]", "", t),
}


def _check_column(df: pd.DataFrame, column: str) -> None:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")


# ---------------------------------------------------------------- missing values

def missing_statistics(df: pd.DataFrame) -> Dict[str, object]:
    """Missing-value statistics by field and by record."""
    total_rows = len(df)
    by_column = pd.DataFrame({
        "字段名": list(df.columns),
        "缺失数": [int(v) for v in df.isna().sum().values],
        "缺失比例": [round(float(v), 4) for v in df.isna().mean().values],
    })
    row_missing = df.isna().sum(axis=1)
    rows_with_missing = int((row_missing > 0).sum())
    return {
        "by_column": by_column,
        "total_rows": total_rows,
        "rows_with_missing": rows_with_missing,
        "rows_missing_ratio": rows_with_missing / total_rows if total_rows else 0.0,
        "row_missing_distribution": row_missing.value_counts().sort_index(),
    }


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """Fill missing values of a column. Returns a new filled DataFrame.

    method: 'mean', 'median', 'mode', 'zero', 'ffill', 'bfill'.
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}。可选：{', '.join(FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    numeric = analysis.is_numeric_series(series)

    if method in ("mean", "median", "zero") and not numeric and method != "zero":
        raise ValueError("均值与中位数填充仅适用于数值型字段。")

    if method == "mean":
        result[column] = series.fillna(series.mean())
    elif method == "median":
        result[column] = series.fillna(series.median())
    elif method == "mode":
        modes = series.mode(dropna=True)
        if not modes.empty:
            result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def delete_missing_values(df: pd.DataFrame, mode: str = "rows",
                          columns: Optional[Sequence[str]] = None,
                          threshold: float = 0.5) -> pd.DataFrame:
    """mode='rows': drop records with missing values (optionally only in given columns).
    mode='columns': drop fields whose missing ratio exceeds threshold."""
    if mode == "rows":
        if columns:
            for c in columns:
                _check_column(df, c)
        result = df.dropna(subset=list(columns) if columns else None)
        return result.reset_index(drop=True)
    if mode == "columns":
        if not 0 <= threshold <= 1:
            raise ValueError("缺失比例阈值必须在 0 到 1 之间。")
        ratios = df.isna().mean()
        to_drop = list(ratios[ratios > threshold].index)
        return df.drop(columns=to_drop)
    raise ValueError("删除模式必须为 'rows' 或 'columns'。")


def _outlier_mask_and_bounds(series: pd.Series, rule: str, threshold: float):
    s = pd.to_numeric(series, errors="coerce").astype(float)
    if rule == "iqr":
        lower, upper, _, _ = analysis.iqr_bounds(s)
    elif rule == "zscore":
        mean = s.mean()
        std = s.std(ddof=1)
        if pd.isna(std) or std == 0:
            lower, upper = mean, mean
        else:
            lower = mean - threshold * std
            upper = mean + threshold * std
    else:
        raise ValueError("异常检测规则必须为 'iqr' 或 'zscore'。")
    mask = ((s < lower) | (s > upper)).fillna(False).astype(bool)
    return mask, lower, upper


def handle_outliers(df: pd.DataFrame, column: str, rule: str = "iqr",
                    action: str = "mark", threshold: float = 3.0) -> pd.DataFrame:
    """Outlier handling.

    rule: 'iqr' or 'zscore'.
    action: 'mark' (adds boolean column), 'clip' (winsorize to bounds),
            'nan' (replace with missing), 'median' (replace with median of normal values).
    """
    _check_column(df, column)
    if not analysis.is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    series = pd.to_numeric(df[column], errors="coerce").astype(float)
    mask, lower, upper = _outlier_mask_and_bounds(series, rule, threshold)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "clip":
        result[column] = series.clip(lower, upper)
    elif action == "nan":
        result[column] = series.mask(mask)
    elif action == "median":
        median = series[~mask].median()
        result[column] = series.mask(mask, median)
    else:
        raise ValueError("异常值处理方式必须为 'mark'、'clip'、'nan' 或 'median'。")
    return result


def zscore_normalize(df: pd.DataFrame, column: str, new_column: Optional[str] = None) -> pd.DataFrame:
    """Add a Z-score normalized column."""
    _check_column(df, column)
    if not analysis.is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    result = df.copy()
    target = new_column or f"{column}_zscore"
    result[target] = analysis.zscore_series(df[column])
    return result


# ---------------------------------------------------------------- row/column transform

def detect_delimiter(series: pd.Series) -> str:
    """Automatically recognize the most frequent delimiter (comma/semicolon/space/Tab)."""
    counts = {d: 0 for d in DELIMITERS}
    for value in series.dropna().astype(str).head(500):
        for d in DELIMITERS:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        raise ValueError("未能自动识别分隔符，请手动指定。")
    return best


def _is_number(text: str) -> bool:
    try:
        float(text)
        return True
    except ValueError:
        return False


def _quote_item(item: str, quote_mode: str, delimiter: str) -> str:
    escaped = item.replace('"', '""')
    if quote_mode == "double":
        return f'"{escaped}"'
    if quote_mode == "single":
        return "'" + item.replace("'", "''") + "'"
    if quote_mode == "minimal":
        special = delimiter in item or any(ch in item for ch in '"\n\r')
        return f'"{escaped}"' if special else item
    if quote_mode == "nonnumeric":
        return item if _is_number(item) else f'"{escaped}"'
    return item


def column_to_rows(df: pd.DataFrame, column: str, delimiter: Optional[str] = None,
                   prefix: str = "", suffix: str = "", quote_mode: str = "none") -> pd.DataFrame:
    """Column-to-row (row-by-row) conversion: each delimited item becomes its own row.

    A column '源行号' records the original 1-based row position.
    """
    _check_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError("文本标记模式不合法。")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    elif delimiter not in DELIMITERS:
        raise ValueError("分隔符不合法。")

    rows = []
    for pos, value in enumerate(df[column].tolist()):
        base = df.iloc[pos].to_dict()
        if pd.isna(value):
            items = [None]
        else:
            text = str(value)
            parts = text.split() if delimiter == " " else text.split(delimiter)
            items = [p.strip() for p in parts if p.strip() != ""] or [None]
        for item in items:
            new_row = dict(base)
            if item is None:
                new_row[column] = None
            else:
                new_row[column] = f"{prefix}{_quote_item(item, quote_mode, delimiter)}{suffix}"
            new_row["源行号"] = pos + 1
            rows.append(new_row)

    columns = list(df.columns) + ["源行号"]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows).reindex(columns=columns)


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  mode: str = "pivot", connector: str = ",",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-to-column conversion.

    mode='pivot': rows sharing a key are spread into columns value_1, value_2, ...
    mode='join' : values sharing a key are concatenated with the connector into one cell.
    """
    _check_column(df, key_column)
    _check_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if mode not in ("pivot", "join"):
        raise ValueError("行转列模式必须为 'pivot' 或 'join'。")

    work = df[[key_column, value_column]].copy()
    work[value_column] = work[value_column].map(
        lambda v: v if pd.isna(v) else f"{prefix}{v}{suffix}"
    )
    if mode == "join":
        grouped = work.groupby(key_column, sort=False, dropna=False)[value_column].agg(
            lambda s: connector.join(str(x) for x in s.dropna())
        )
        return grouped.reset_index()

    work["_序号"] = work.groupby(key_column, sort=False, dropna=False).cumcount() + 1
    wide = work.pivot(index=key_column, columns="_序号", values=value_column)
    wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
    return wide.reset_index()


# ---------------------------------------------------------------- formatting

def load_mapping_file(path: str) -> Dict[str, str]:
    """Load an enumerated-value mapping table. First column: original, second: new value.
    Supports .xlsx, .csv and .json (object of original->new)."""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("JSON 映射文件必须是 {原值: 新值} 格式的对象。")
        return {str(k).strip(): ("" if v is None else str(v)) for k, v in data.items()}
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .xlsx、.csv 或 .json 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping: Dict[str, str] = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value)
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str],
                        keep_unmapped: bool = True) -> pd.DataFrame:
    """Replace enumerated values according to a key-value mapping."""
    _check_column(df, column)
    lookup = {str(k).strip(): v for k, v in mapping.items()}

    def _replace(value):
        if pd.isna(value):
            return value
        key = str(value).strip()
        if key in lookup:
            return lookup[key]
        return value if keep_unmapped else np.nan

    result = df.copy()
    result[column] = df[column].map(_replace)
    return result


def format_numbers(df: pd.DataFrame, column: str, decimals: int = 2, mode: str = "decimal") -> pd.DataFrame:
    """Numeric formatting: 'decimal', 'percent' or 'scientific'. Output is formatted text."""
    _check_column(df, column)
    if mode not in NUMBER_FORMAT_MODES:
        raise ValueError("数值格式化模式不合法。")
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    series = pd.to_numeric(df[column], errors="coerce")
    if series.isna().all() and df[column].notna().any():
        raise ValueError(f"字段 '{column}' 不包含可格式化的数值。")
    if mode == "decimal":
        func = lambda x: f"{x:.{decimals}f}"
    elif mode == "percent":
        func = lambda x: f"{x * 100:.{decimals}f}%"
    else:
        func = lambda x: f"{x:.{decimals}e}"
    result = df.copy()
    result[column] = series.map(lambda x: x if pd.isna(x) else func(float(x)))
    return result


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = "%Y-%m-%d") -> pd.DataFrame:
    """Standardize date values to a format (default ISO 8601 date: YYYY-MM-DD)."""
    _check_column(df, column)
    if not fmt:
        raise ValueError("日期格式不能为空。")
    try:
        datetime(2000, 1, 1).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式不合法：{exc}") from exc
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    if parsed.isna().all() and original.notna().any():
        raise ValueError(f"字段 '{column}' 无法识别为日期。")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in STRING_PROCESSORS:
        raise ValueError("字符串处理模式不合法。")
    func = STRING_PROCESSORS[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


# ---------------------------------------------------------------- saving helpers

def ensure_directory(path: str) -> None:
    if path:
        os.makedirs(path, exist_ok=True)
