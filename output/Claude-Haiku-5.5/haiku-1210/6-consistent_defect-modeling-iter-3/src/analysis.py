"""统计分析模块：异常值检测、描述性统计、频数分布与相关系数。"""

from __future__ import annotations

from typing import Dict, List, Tuple

import pandas as pd

NUMERICAL_DISTINCT_THRESHOLD = 10  # 不同取值数大于该值的数值字段才做数值型统计
BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def is_numeric_series(series: pd.Series) -> bool:
    """判断序列是否为数值型（排除布尔型）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def numeric_columns(df: pd.DataFrame) -> List[str]:
    """返回所有数值型字段名称。"""
    return [str(col) for col in df.columns if is_numeric_series(df[col])]


def is_numerical_field(df: pd.DataFrame, column: str) -> bool:
    """数值字段且不同取值数大于10时视为数值型字段，否则为分类字段。"""
    series = df[column]
    return is_numeric_series(series) and series.nunique(dropna=True) > NUMERICAL_DISTINCT_THRESHOLD


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    """计算IQR判定的下界与上界（Q1-1.5*IQR, Q3+1.5*IQR）。"""
    values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用IQR算法识别数值字段异常值，返回异常值所在的记录。"""
    _check_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    lower, upper = iqr_bounds(values)
    mask = (values < lower) | (values > upper)
    return df[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段返回 mean/median/std/range/quartiles（含 "25%"、"75%"）；
    其他字段（分类字段与文本字段）返回 counts/frequencies/mode/unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if is_numerical_field(df, column):
        values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    values = series.dropna()
    total = len(values)
    counts = values.value_counts()
    counts_dict = {str(key): int(count) for key, count in counts.items()}
    frequencies = {
        str(key): (int(count) / total if total else 0.0) for key, count in counts.items()
    }
    mode = str(counts.index[0]) if not counts.empty else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(counts.shape[0]),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           binning_method: str = "equal_width",
                           bin_count: int = 10) -> pd.DataFrame:
    """生成数值字段频数分布表（等宽或等频分箱）。"""
    _check_column(df, column)
    if binning_method not in BINNING_METHODS:
        raise ValueError("分箱方式必须为 equal_width 或 equal_frequency。")
    if bin_count < 2:
        raise ValueError("分箱数量不能小于 2。")
    values = pd.to_numeric(df[column], errors="coerce").dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if binning_method == "equal_width":
        categories = pd.cut(values, bins=bin_count)
    else:
        categories = pd.qcut(values, q=bin_count, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "count": int(count),
            "frequency_rate": (int(count) / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "count", "frequency_rate"])


def correlation(df: pd.DataFrame, column_a: str, column_b: str,
                method: str = "pearson") -> Dict[str, object]:
    """计算两个数值字段之间的相关系数（Pearson 或 Spearman）。"""
    _check_column(df, column_a)
    _check_column(df, column_b)
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    pair = pd.DataFrame({
        "a": pd.to_numeric(df[column_a], errors="coerce"),
        "b": pd.to_numeric(df[column_b], errors="coerce"),
    }).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本不足 3 条，无法计算相关系数。")
    coefficient = pair["a"].corr(pair["b"], method=method)
    return {"method": method, "coefficient": float(coefficient), "sample_size": int(len(pair))}


def correlation_matrix(df: pd.DataFrame, columns: List[str], method: str = "pearson") -> pd.DataFrame:
    """计算多个数值字段之间的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    numeric = pd.DataFrame({
        col: pd.to_numeric(df[col], errors="coerce") for col in columns
    })
    return numeric.corr(method=method)
