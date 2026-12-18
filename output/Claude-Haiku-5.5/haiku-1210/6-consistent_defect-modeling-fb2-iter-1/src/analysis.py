"""统计分析模块：字段类型识别、描述性统计、IQR 异常值检测、频数分布与相关分析。"""
from __future__ import annotations

import re
import warnings
from typing import Dict, Tuple

import pandas as pd

CATEGORICAL_THRESHOLD = 10
DTYPE_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}

_THOUSANDS_PATTERN = r"(?<=\d),(?=\d{3}(?!\d))"


def _clean_text_numbers(series: pd.Series) -> pd.Series:
    """将文本形式的数值规范化：去除首尾空格，去除千分位逗号。缺失值保持为缺失。"""
    cleaned = series.astype(str).str.strip().str.replace(_THOUSANDS_PATTERN, "", regex=True)
    return cleaned.where(series.notna())


def coerce_numeric(series: pd.Series) -> pd.Series:
    """统一的数值转换：数值型直接转换；文本型先清洗（去空格、千分位逗号）再转换，无法转换的为 NaN。"""
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    return pd.to_numeric(_clean_text_numbers(series), errors="coerce")


def detect_data_type(series: pd.Series) -> str:
    """识别字段类型，返回 numerical / text / date。"""
    if pd.api.types.is_bool_dtype(series):
        return "text"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    sample = _clean_text_numbers(non_null.head(200))
    numeric = pd.to_numeric(sample, errors="coerce")
    if numeric.notna().all():
        return "numerical"
    stripped = non_null.head(200).astype(str).str.strip()
    if stripped.str.contains(r"\d", regex=True).all():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(stripped, errors="coerce")
        if parsed.notna().mean() >= 0.95:
            return "date"
    return "text"


def is_numeric_field(series: pd.Series) -> bool:
    """数值型且唯一值数量大于 10 的字段。"""
    return (detect_data_type(series) == "numerical"
            and int(series.nunique(dropna=True)) > CATEGORICAL_THRESHOLD)


def is_categorical_field(series: pd.Series) -> bool:
    """数值型且唯一值数量不超过 10 的字段为分类字段；文本字段不视为分类字段。"""
    return (detect_data_type(series) == "numerical"
            and int(series.nunique(dropna=True)) <= CATEGORICAL_THRESHOLD)


def to_numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """返回数值型字段的数值序列，非数值型字段抛出 ValueError。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if detect_data_type(df[column]) != "numerical":
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return coerce_numeric(df[column])


def get_field_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """解析字段元数据：字段名、数据类型、缺失比例、唯一值数量、是否分类字段。"""
    rows = []
    total = len(df)
    for col in df.columns:
        series = df[col]
        dtype = detect_data_type(series)
        missing = float(series.isna().sum()) / total if total else 0.0
        rows.append({
            "字段名": col,
            "数据类型": DTYPE_LABELS[dtype],
            "缺失比例": round(missing, 4),
            "唯一值数量": int(series.nunique(dropna=True)),
            "是否分类字段": "是" if is_categorical_field(series) else "否",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例", "唯一值数量", "是否分类字段"])


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。
    数值型字段：返回 mean/median/std/range/quartiles。
    非数值字段（文本、日期）以及唯一值不超过 10 的数值字段：额外返回 counts/frequencies/mode/unique_count。
    唯一值超过 10 的数值字段只返回数值统计量。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    result: dict = {}

    if detect_data_type(series) == "numerical":
        values = coerce_numeric(series).dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有有效数值。")
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        result.update({
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        })

    if not is_numeric_field(series):
        non_null = series.dropna().astype(str)
        if non_null.empty:
            raise ValueError("该字段没有有效数据。")
        counts = non_null.value_counts()
        total = int(counts.sum())
        result.update({
            "counts": {str(k): int(v) for k, v in counts.items()},
            "frequencies": {str(k): float(v) / total for k, v in counts.items()},
            "mode": str(counts.index[0]),
            "unique_count": int(counts.size),
        })
    return result


def iqr_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float]:
    """返回 IQR 算法的下界与上界（Q1-1.5IQR, Q3+1.5IQR）。"""
    values = to_numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def outlier_mask_iqr(df: pd.DataFrame, column: str) -> pd.Series:
    """IQR 异常值布尔掩码。"""
    values = to_numeric_series(df, column)
    lower, upper = iqr_bounds(df, column)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法检测数值字段异常值，返回异常值所在的行。"""
    mask = outlier_mask_iqr(df, column)
    return df.loc[mask].copy()


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "equal_width", bins: int = 10) -> pd.DataFrame:
    """数值字段频数分布表，method 为 equal_width（等宽）或 equal_frequency（等频）。"""
    values = to_numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方法：{method}")
    counts = categories.value_counts(sort=False)
    rows = [{"区间下限": float(iv.left), "区间上限": float(iv.right), "频数": int(c)}
            for iv, c in counts.items()]
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数"])


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵，method 为 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("相关分析至少需要两个数值字段。")
    numeric = pd.DataFrame({c: to_numeric_series(df, c) for c in columns})
    return numeric.corr(method=method)
