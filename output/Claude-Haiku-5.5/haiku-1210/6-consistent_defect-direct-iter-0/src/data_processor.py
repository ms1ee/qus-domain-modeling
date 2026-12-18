"""Data format operations, formatting, missing value handling and outlier processing."""

import re
from typing import Dict, List, Optional, Sequence

import pandas as pd

from .analysis import (
    coerce_numeric,
    iqr_bounds,
    iqr_outlier_mask,
    numeric_column,
    zscore_outlier_mask,
    zscore_values,
)

DELIMITERS: Dict[str, str] = {"逗号": ",", "分号": ";", "竖线": "|", "空格": " ", "制表符": "\t"}
TEXT_MARKS: Dict[str, str] = {"none": "", "single": "'", "double": '"'}
NUMBER_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "remove_special")
ISO_DATE_FORMATS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
SPECIAL_CHAR_PATTERN = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\s]")


def _check_columns(df: pd.DataFrame, columns: Sequence) -> None:
    missing = [str(c) for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(missing)}")


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df: pd.DataFrame, column, method: str) -> pd.DataFrame:
    """Fill missing values of a numerical field.

    method: "mean", "median", "mode", or a custom numeric value given as a string.
    Returns a new DataFrame with the filled column.
    """
    _check_columns(df, [column])
    numeric = numeric_column(df, column)
    method_norm = str(method).strip().lower()
    if method_norm == "mean":
        value = numeric.mean()
    elif method_norm == "median":
        value = numeric.median()
    elif method_norm == "mode":
        modes = numeric.mode()
        if modes.empty:
            raise ValueError("无法计算众数：该字段没有有效数据。")
        value = modes.iloc[0]
    else:
        try:
            value = float(method)
        except (TypeError, ValueError) as exc:
            raise ValueError("填充方式无效：请使用 mean、median、mode 或具体数值。") from exc
    if pd.isna(value):
        raise ValueError("无法计算填充值：该字段没有有效数据。")
    result = df.copy()
    result[column] = numeric.fillna(float(value))
    return result


def delete_missing_rows(df: pd.DataFrame, columns: Optional[Sequence] = None) -> pd.DataFrame:
    if columns:
        _check_columns(df, columns)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def missing_record_stats(df: pd.DataFrame) -> dict:
    """Missing value statistics at record level."""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum())
    return {
        "总记录数": total,
        "含缺失值记录数": with_missing,
        "含缺失值记录占比": (with_missing / total) if total else 0.0,
        "缺失单元格总数": int(df.isna().sum().sum()),
    }


# ---------------------------------------------------------------- outliers

def mark_outliers(df: pd.DataFrame, column, method: str = "iqr", threshold: float = 3.0) -> pd.DataFrame:
    """Add a boolean marker column for outliers."""
    mask = _outlier_mask(df, column, method, threshold)
    result = df.copy()
    result[f"{column}_异常标记"] = mask
    return result


def replace_outliers(df: pd.DataFrame, column, method: str = "iqr", strategy: str = "median",
                     threshold: float = 3.0) -> pd.DataFrame:
    """Replace outliers.

    strategy "median": outliers replaced with the median of non-outlier values.
    strategy "clip": outliers clipped to IQR bounds (IQR method only).
    """
    mask = _outlier_mask(df, column, method, threshold)
    numeric = numeric_column(df, column)
    result = df.copy()
    if strategy == "median":
        value = numeric[~mask].median()
        if pd.isna(value):
            raise ValueError("无法计算替换值：没有非异常值数据。")
        new_values = numeric.mask(mask, value)
    elif strategy == "clip":
        if method != "iqr":
            raise ValueError("截断至边界仅适用于IQR方法。")
        lower, upper, _, _, _ = iqr_bounds(numeric)
        new_values = numeric.clip(lower, upper)
    else:
        raise ValueError("替换策略无效，应为 median 或 clip。")
    result[column] = new_values
    return result


def zscore_transform(df: pd.DataFrame, column, threshold: float = 3.0) -> pd.DataFrame:
    """Z-score normalization: adds the z-score column and a flag for |z| > threshold."""
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    z = zscore_values(df, column)
    result = df.copy()
    result[f"{column}_Z分数"] = z.round(4)
    result[f"{column}_Z异常"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result


def _outlier_mask(df: pd.DataFrame, column, method: str, threshold: float) -> pd.Series:
    if method == "iqr":
        return iqr_outlier_mask(df, column)
    if method == "zscore":
        return zscore_outlier_mask(df, column, threshold)
    raise ValueError("异常值检测方法无效，应为 iqr 或 zscore。")


# ---------------------------------------------------------------- formatting

def map_values(df: pd.DataFrame, column, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key=value mapping."""
    _check_columns(df, [column])

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value), value)

    result = df.copy()
    result[column] = result[column].map(_map)
    return result


def format_numeric(df: pd.DataFrame, columns: Sequence, mode: str = "decimal",
                   decimals: int = 2) -> pd.DataFrame:
    """Numerical formatting: decimal places, percentage, or scientific notation."""
    _check_columns(df, columns)
    if mode not in NUMBER_FORMAT_MODES:
        raise ValueError("数值格式模式无效。")
    result = df.copy()
    for column in columns:
        numeric = coerce_numeric(result[column])
        if numeric is None:
            raise ValueError(f"字段 '{column}' 不是数值字段。")
        if mode == "decimal":
            result[column] = numeric.round(decimals)
        elif mode == "percent":
            result[column] = numeric.map(
                lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
        else:
            result[column] = numeric.map(
                lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return result


def standardize_dates(df: pd.DataFrame, column, include_time: bool = False) -> pd.DataFrame:
    """Convert dates to ISO 8601. Unparseable values are kept unchanged."""
    _check_columns(df, [column])
    fmt = ISO_DATE_FORMATS["datetime" if include_time else "date"]
    parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), df[column])
    return result


def process_strings(df: pd.DataFrame, columns: Sequence, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    _check_columns(df, columns)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")

    def _process(value):
        if pd.isna(value):
            return value
        text = str(value)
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
        return SPECIAL_CHAR_PATTERN.sub("", text)

    result = df.copy()
    for column in columns:
        result[column] = result[column].map(_process)
    return result


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df: pd.DataFrame, key_col, value_col, delimiter: str = ",",
                  connector: str = "", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-to-column conversion: rows sharing the same key are aggregated into one row.

    Each value becomes prefix + value + suffix; values are joined by
    delimiter + connector.
    """
    _check_columns(df, [key_col, value_col])
    if key_col == value_col:
        raise ValueError("聚合键字段与值字段不能相同。")
    separator = delimiter + connector
    rows = []
    for key, group in df.groupby(key_col, sort=False, dropna=False):
        items = [f"{prefix}{value}{suffix}" for value in group[value_col].dropna()]
        rows.append({str(key_col): key, str(value_col): separator.join(items)})
    return pd.DataFrame(rows, columns=[str(key_col), str(value_col)])


def column_to_row(df: pd.DataFrame, columns: Sequence, connector: str = "",
                  prefix: str = "", suffix: str = "", text_mark: str = "none") -> pd.DataFrame:
    """Column-to-row conversion (row-by-row mode). The delimiter is always a comma.

    Each row's selected cells are marked (per text_mark), joined with ","+connector,
    and wrapped with prefix/suffix.
    """
    _check_columns(df, columns)
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记模式无效。")
    mark = TEXT_MARKS[text_mark]
    separator = "," + connector
    results: List[str] = []
    for _, row in df[list(columns)].iterrows():
        cells = ["" if pd.isna(value) else f"{mark}{value}{mark}" for value in row.values]
        results.append(f"{prefix}{separator.join(cells)}{suffix}")
    return pd.DataFrame({"行转换结果": results})
