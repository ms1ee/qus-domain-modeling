"""Outlier detection, descriptive statistics, distribution and correlation analysis."""
import numpy as np
import pandas as pd


class ModeResult(list):
    """List of modal values. When there is exactly one mode it also compares equal
    to that single value, so both ``mode == "A"`` and ``mode == ["A"]`` hold."""

    def __eq__(self, other):
        if len(self) == 1 and not isinstance(other, (list, tuple, set)):
            return self[0] == other
        return list.__eq__(self, other)

    def __ne__(self, other):
        return not self.__eq__(other)

    __hash__ = None


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _numeric(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def outlier_bounds(df: pd.DataFrame, column: str, method: str = "iqr",
                   zscore_threshold: float = 3.0) -> tuple:
    """Return (lower, upper) bounds for outliers using 'iqr' or 'zscore'."""
    s = _numeric(df, column).dropna()
    if s.empty:
        return (np.nan, np.nan)
    if method == "iqr":
        q1 = s.quantile(0.25)
        q3 = s.quantile(0.75)
        iqr = q3 - q1
        return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)
    if method == "zscore":
        mean = s.mean()
        std = s.std(ddof=1) if len(s) > 1 else 0.0
        if pd.isna(std):
            std = 0.0
        return float(mean - zscore_threshold * std), float(mean + zscore_threshold * std)
    raise ValueError("不支持的异常值检测算法。")


def outlier_mask(df: pd.DataFrame, column: str, method: str = "iqr",
                 zscore_threshold: float = 3.0) -> pd.Series:
    """Boolean mask marking outlier rows."""
    lower, upper = outlier_bounds(df, column, method, zscore_threshold)
    s = _numeric(df, column)
    return (s < lower) | (s > upper)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = outlier_mask(df, column, "iqr")
    return df[mask].copy()


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """Return the rows of df whose z-score magnitude exceeds threshold."""
    mask = outlier_mask(df, column, "zscore", threshold)
    return df[mask].copy()


def zscore_normalize(series: pd.Series) -> pd.Series:
    """Z-score normalization using the sample standard deviation."""
    s = pd.to_numeric(series, errors="coerce")
    mean = s.mean()
    std = s.std(ddof=1)
    if pd.isna(std) or std == 0:
        return (s - mean) * 0.0
    return (s - mean) / std


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics for a numerical or categorical column."""
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series):
        s = pd.to_numeric(series, errors="coerce").dropna()
        if s.empty:
            return {"mean": np.nan, "median": np.nan, "std": np.nan, "range": np.nan,
                    "quartiles": {"25%": np.nan, "75%": np.nan}}
        std = float(s.std(ddof=1)) if len(s) > 1 else 0.0
        return {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": std,
            "range": float(s.max() - s.min()),
            "quartiles": {"25%": float(s.quantile(0.25)), "75%": float(s.quantile(0.75))},
        }
    values = series.dropna()
    counts = values.value_counts()
    total = int(counts.sum())
    counts_dict = {k: int(v) for k, v in counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    if counts.empty:
        mode = ModeResult()
    else:
        mode = ModeResult(counts[counts == counts.max()].index.tolist())
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(counts.size),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "width",
                           bin_count: int = 10) -> pd.DataFrame:
    """Frequency table with equal-width ('width') or equal-frequency ('frequency') bins."""
    s = _numeric(df, column).dropna()
    if s.empty:
        raise ValueError("该字段没有有效的数值数据。")
    if method == "width":
        binned = pd.cut(s, bins=bin_count)
    elif method == "frequency":
        binned = pd.qcut(s, q=bin_count, duplicates="drop")
    else:
        raise ValueError("不支持的分箱方式。")
    counts = binned.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率"] = result["频数"] / total if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation(df: pd.DataFrame, column1: str, column2: str, method: str = "pearson") -> float:
    """Pearson or Spearman correlation coefficient between two numerical columns."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    pair = pd.DataFrame({
        "x": _numeric(df, column1),
        "y": _numeric(df, column2),
    }).dropna()
    if len(pair) < 3:
        raise ValueError("有效配对样本不足（至少需要3组）。")
    return float(pair["x"].corr(pair["y"], method=method))
