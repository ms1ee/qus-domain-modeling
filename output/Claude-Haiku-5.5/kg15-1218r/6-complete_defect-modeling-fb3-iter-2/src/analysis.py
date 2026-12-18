"""统计分析：IQR 异常值检测、描述性统计、频数分布与相关系数。"""
from __future__ import annotations

import pandas as pd

from src.data_import import infer_data_type


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _to_numeric(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(df: pd.DataFrame, column: str, k: float = 1.5) -> tuple[float, float]:
    """返回 IQR 算法的下界与上界：[Q1 - k*IQR, Q3 + k*IQR]。"""
    s = _to_numeric(df, column).dropna()
    if s.empty:
        raise ValueError(f"字段 {column} 没有可用的数值数据。")
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段中的异常值，返回异常值所在的行。"""
    s = _to_numeric(df, column)
    lower, upper = iqr_bounds(df, column)
    mask = s.notna() & ((s < lower) | (s > upper))
    return df.loc[mask.to_numpy()].copy()


def get_descriptive_stats(df, column) -> dict:
    """数值字段返回均值、中位数、标准差、极差、四分位数；分类字段返回频数、频率、众数、唯一值数。"""
    _check_column(df, column)
    if infer_data_type(df[column]) == "numerical":
        s = _to_numeric(df, column).dropna()
        if s.empty:
            raise ValueError(f"字段 {column} 没有有效的数值数据。")
        std = float(s.std(ddof=1)) if len(s) > 1 else 0.0
        return {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": std,
            "range": float(s.max() - s.min()),
            "quartiles": {
                "25%": float(s.quantile(0.25)),
                "75%": float(s.quantile(0.75)),
            },
        }

    series = df[column].dropna().astype(str)
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")
    counts = series.value_counts()
    total = int(counts.sum())
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "width", bins: int = 10) -> pd.DataFrame:
    """数值字段频数分布表。method: width（等宽）或 frequency（等频）。"""
    s = _to_numeric(df, column).dropna()
    if s.empty:
        raise ValueError(f"字段 {column} 没有有效的数值数据。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    if method == "width":
        categories = pd.cut(s, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(s, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法仅支持 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    rows = [{"区间下限": float(iv.left), "区间上限": float(iv.right), "频数": int(c)}
            for iv, c in counts.items()]
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数"])


def correlation_matrix(df: pd.DataFrame, columns: list[str], method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵，method 支持 pearson 或 spearman。"""
    method = method.lower()
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    numeric = pd.DataFrame({c: _to_numeric(df, c) for c in columns})
    return numeric.corr(method=method)
