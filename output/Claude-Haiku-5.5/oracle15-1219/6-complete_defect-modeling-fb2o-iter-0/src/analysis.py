"""Outlier detection, Z-score normalization, descriptive statistics, distribution and correlation analysis."""
import numpy as np
import pandas as pd
from pandas.api import types as ptypes

OUTLIER_HANDLING = ("mark", "clip", "nan")
BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def is_numeric_column(df: pd.DataFrame, column: str) -> bool:
    series = df[column]
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    if not is_numeric_column(df, column):
        raise ValueError(f"字段“{column}”不是数值型字段。")
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(series) -> tuple:
    """Return (Q1, Q3, lower_bound, upper_bound) using the 1.5*IQR rule."""
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        raise ValueError("字段没有有效数值。")
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    series = _numeric_series(df, column)
    _, _, lower, upper = iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df.loc[mask]


def handle_outliers(df, column, handling: str):
    """Mark, clip (replace with IQR bounds) or set outliers to missing.

    Returns (new_df, outlier_count).
    """
    if handling not in OUTLIER_HANDLING:
        raise ValueError("不支持的异常值处理方式。")
    series = _numeric_series(df, column)
    _, _, lower, upper = iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    count = int(mask.sum())
    result = df.copy()
    if handling == "mark":
        result[f"{column}_是否异常"] = mask.values
    elif handling == "clip":
        result[column] = series.clip(lower, upper)
    else:
        result[column] = series.mask(mask)
    return result, count


def zscore_normalize(df, column, new_column=None):
    """Add a Z-score normalized column. Returns (new_df, {"mean": .., "standardDeviation": ..})."""
    series = _numeric_series(df, column)
    mean = float(series.mean())
    std = float(series.std(ddof=0))
    name = new_column or f"{column}_zscore"
    result = df.copy()
    if np.isfinite(std) and std != 0:
        result[name] = (series - mean) / std
    else:
        result[name] = np.nan
    return result, {"mean": mean, "standardDeviation": std}


def get_descriptive_stats(df, column) -> dict:
    """Descriptive statistics.

    Numerical column: mean, median, std, range, quartiles {"25%", "75%"}.
    Categorical column: counts (absolute frequency per value), frequencies (proportion per value),
    mode, unique_count.
    """
    _check_column(df, column)
    if is_numeric_column(df, column):
        s = pd.to_numeric(df[column], errors="coerce").dropna()
        if s.empty:
            raise ValueError("字段没有有效数值，无法计算描述性统计。")
        return {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": float(s.std()) if len(s) > 1 else 0.0,
            "range": float(s.max() - s.min()),
            "quartiles": {
                "25%": float(s.quantile(0.25)),
                "75%": float(s.quantile(0.75)),
            },
        }
    s = df[column].dropna().astype(str)
    counts = s.value_counts()
    total = int(counts.sum())
    if total == 0:
        raise ValueError("字段没有有效取值，无法计算描述性统计。")
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, method: str, bin_count: int) -> pd.DataFrame:
    """Frequency distribution table with equal-width or equal-frequency bins."""
    if method not in BINNING_METHODS:
        raise ValueError("不支持的分箱方式。")
    if bin_count < 1:
        raise ValueError("分箱数量必须大于0。")
    s = _numeric_series(df, column).dropna()
    if s.empty:
        raise ValueError("字段没有有效数值，无法生成频数分布。")
    if method == "equal_width":
        cats = pd.cut(s, bins=bin_count)
    else:
        cats = pd.qcut(s, q=bin_count, duplicates="drop")
    counts = cats.value_counts(sort=False)
    rows = [
        {"区间下限": float(iv.left), "区间上限": float(iv.right), "频数": int(c)}
        for iv, c in counts.items()
    ]
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数"])


def correlation(df, column_a, column_b, method: str = "pearson") -> float:
    """Correlation coefficient between two numeric fields (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("不支持的相关系数方法。")
    if column_a == column_b:
        raise ValueError("请选择两个不同的字段。")
    a = _numeric_series(df, column_a).rename("A")
    b = _numeric_series(df, column_b).rename("B")
    pair = pd.concat([a, b], axis=1).dropna()
    if len(pair) < 3:
        raise ValueError("有效配对样本不足（至少需要3个）。")
    return float(pair["A"].corr(pair["B"], method=method))
