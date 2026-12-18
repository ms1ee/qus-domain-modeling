"""统计分析：描述性统计、频数分布、相关系数与 IQR / Z-score 异常值检测。"""

from typing import Any, Dict, Optional, Tuple

import pandas as pd


def require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def require_numeric(df: pd.DataFrame, column: str) -> None:
    require_column(df, column)
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise TypeError(f"字段 '{column}' 不是数值类型。")


def get_iqr_bounds(series: pd.Series, k: float = 1.5) -> Tuple[float, float]:
    """返回 IQR 方法的下界与上界：[Q1 - k*IQR, Q3 + k*IQR]。"""
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


def get_outlier_bounds(series: pd.Series, method: str = "iqr",
                       threshold: Optional[float] = None) -> Tuple[float, float]:
    """返回异常值判定边界。method: 'iqr' 或 'zscore'。"""
    if method == "iqr":
        return get_iqr_bounds(series)
    if method == "zscore":
        if threshold is None or threshold <= 0:
            raise ValueError("Z-score 阈值必须为大于 0 的数字。")
        mean = float(series.mean())
        std = float(series.std())
        return mean - threshold * std, mean + threshold * std
    raise ValueError(f"不支持的异常值检测方法：{method}")


def get_outlier_mask(series: pd.Series, method: str = "iqr",
                     threshold: Optional[float] = None) -> pd.Series:
    low, high = get_outlier_bounds(series, method, threshold)
    mask = (series < low) | (series > high)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    require_numeric(df, column)
    mask = get_outlier_mask(df[column], "iqr")
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """数值字段返回 mean/median/std/range/quartiles；分类字段返回 counts/frequencies/mode/unique_count。"""
    require_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        clean = series.dropna().astype(float)
        if clean.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std()),
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }
    counts = series.value_counts(dropna=True)
    total = int(counts.sum())
    count_dict = {k: int(v) for k, v in counts.items()}
    freq_dict = {k: (int(v) / total if total else 0.0) for k, v in counts.items()}
    mode = counts.index[0] if len(counts) else None
    return {
        "counts": count_dict,
        "frequencies": freq_dict,
        "mode": mode,
        "unique_count": int(series.nunique(dropna=True)),
    }


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """数值字段频数分布表。method: 'width'（等宽）或 'frequency'（等频）。"""
    require_numeric(df, column)
    if bins < 2:
        raise ValueError("分箱数量至少为 2。")
    series = df[column].dropna().astype(float)
    if series.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if method == "width":
        cats = pd.cut(series, bins=bins, include_lowest=True)
    elif method == "frequency":
        cats = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(v) for v in counts.values],
    })
    table["频率"] = table["频数"] / total if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    table["累计频率"] = table["累计频数"] / total if total else 0.0
    return table


def correlation_matrix(df: pd.DataFrame, columns=None, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵。method: 'pearson' 或 'spearman'。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns:
        for col in columns:
            require_numeric(df, col)
        cols = list(columns)
    else:
        cols = [c for c in df.columns
                if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return df[cols].astype(float).corr(method=method)
