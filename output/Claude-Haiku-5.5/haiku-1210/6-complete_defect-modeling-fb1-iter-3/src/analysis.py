"""统计分析模块：描述性统计、IQR 异常值检测、频数分布与相关系数。"""

from typing import Any, Dict, Tuple

import pandas as pd

IQR_MULTIPLIER = 1.5
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")


def _check_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _is_numeric_column(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def compute_iqr_bounds(series: pd.Series) -> Tuple[float, float, float, float]:
    """计算 IQR 边界，返回 (下界, 上界, Q1, Q3)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有可用的数值数据，无法计算 IQR。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    lower = q1 - IQR_MULTIPLIER * iqr
    upper = q3 + IQR_MULTIPLIER * iqr
    return lower, upper, q1, q3


def detect_outliers_iqr(df: pd.DataFrame, column: Any) -> pd.DataFrame:
    """基于 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    _check_column(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    lower, upper, _, _ = compute_iqr_bounds(numeric)
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: Any) -> Dict[str, Any]:
    """描述性统计。

    数值字段返回键：mean, median, std, range, quartiles（含 "25%"、"75%"）。
    分类字段返回键：counts, frequencies, mode, unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric_column(series):
        values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有可用的数值数据。")
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    non_null = series.dropna().astype(str)
    counts_series = non_null.value_counts()
    total = int(counts_series.sum())
    counts = {str(k): int(v) for k, v in counts_series.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    mode = str(counts_series.index[0]) if not counts_series.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts_series)),
    }


def frequency_distribution(df: pd.DataFrame, column: Any,
                           method: str = "width", bins: int = 10) -> pd.DataFrame:
    """数值字段频数分布。method: width（等宽）或 frequency（等频）。

    返回 DataFrame，列为 lower_bound、upper_bound、count。
    """
    _check_column(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    if bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = pd.to_numeric(df[column], errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有可用的数值数据。")
    if method == "width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows = [
        {"lower_bound": float(interval.left), "upper_bound": float(interval.right), "count": int(count)}
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "count"])


def correlation_coefficient(df: pd.DataFrame, column_a: Any, column_b: Any,
                            method: str = "pearson") -> float:
    """计算两个数值字段的相关系数（pearson 或 spearman）。"""
    _check_column(df, column_a)
    _check_column(df, column_b)
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    pair = pd.DataFrame({
        "a": pd.to_numeric(df[column_a], errors="coerce"),
        "b": pd.to_numeric(df[column_b], errors="coerce"),
    }).dropna()
    if len(pair) < 3:
        raise ValueError("有效配对样本不足 3 条，无法计算相关系数。")
    value = pair["a"].corr(pair["b"], method=method)
    if pd.isna(value):
        raise ValueError("无法计算相关系数（字段可能为常数列）。")
    return float(value)
