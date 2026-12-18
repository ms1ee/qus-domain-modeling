"""Outlier detection, normalization, descriptive statistics, distributions and correlation."""
import numpy as np
import pandas as pd

from src.metadata import is_numeric_column


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _numeric_values(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    values = pd.to_numeric(df[column], errors="coerce").dropna().astype(float)
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    return values


# ---------------------------------------------------------------- IQR

def iqr_bounds(df: pd.DataFrame, column: str):
    """Lower and upper IQR fences (Q1 - 1.5*IQR, Q3 + 1.5*IQR)."""
    values = _numeric_values(df, column)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows whose value lies outside the IQR fences."""
    low, high = iqr_bounds(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    mask = ((numeric < low) | (numeric > high)).fillna(False).astype(bool)
    return df.loc[mask].copy()


# ---------------------------------------------------------------- Z-score

def zscore_bounds(df: pd.DataFrame, column: str, threshold: float = 3.0):
    """Return (low, high, mean, std) where low/high = mean -/+ threshold*std (population std)."""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = _numeric_values(df, column)
    mean = float(values.mean())
    std = float(values.std(ddof=0))
    if not np.isfinite(std) or std == 0:
        raise ValueError("字段标准差为 0，无法进行 Z-score 计算。")
    return mean - threshold * std, mean + threshold * std, mean, std


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float = 3.0):
    """Z-score normalization. Returns (DataFrame with '<column>_zscore', boolean outlier mask)."""
    _, _, mean, std = zscore_bounds(df, column, threshold)
    numeric = pd.to_numeric(df[column], errors="coerce")
    z = (numeric - mean) / std
    mask = (z.abs() > threshold).fillna(False).astype(bool)
    result = df.copy()
    result[f"{column}_zscore"] = z.round(4)
    return result, mask


def handle_outliers(df: pd.DataFrame, column: str, handling: str = "mark",
                    method: str = "iqr", z_threshold: float = 3.0) -> pd.DataFrame:
    """Detect outliers (IQR or Z-score) and handle them.

    handling: 'mark' (adds '<column>_is_outlier'), 'remove',
              'replace_median' (replace with median), 'clip' (cap to bounds).
    """
    if method == "iqr":
        low, high = iqr_bounds(df, column)
    elif method == "zscore":
        low, high, _, _ = zscore_bounds(df, column, z_threshold)
    else:
        raise ValueError("检测方法必须为 iqr 或 zscore。")
    numeric = pd.to_numeric(df[column], errors="coerce")
    mask = ((numeric < low) | (numeric > high)).fillna(False).astype(bool)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_is_outlier"] = mask
    elif handling == "remove":
        result = result.loc[~mask].reset_index(drop=True)
    elif handling == "replace_median":
        median = float(_numeric_values(df, column).median())
        result[column] = numeric.mask(mask, median)
    elif handling == "clip":
        result[column] = numeric.clip(low, high)
    else:
        raise ValueError("不支持的异常值处理方式。")
    return result


# ---------------------------------------------------------------- descriptive statistics

def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std (sample), range, quartiles {"25%", "75%"}.
    Categorical column -> keys: counts, frequencies (ratio per value), mode (list of modal values),
                          unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        values = _numeric_values(df, column)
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
    counts = non_null.value_counts()
    total = int(counts.sum())
    counts_dict = {str(k): int(v) for k, v in counts.items()}
    frequencies = {str(k): (int(v) / total if total else 0.0) for k, v in counts.items()}
    if counts.empty:
        modes = []
    else:
        modes = [str(k) for k in counts.index[counts == counts.max()]]
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": modes,
        "unique_count": int(counts.shape[0]),
    }


# ---------------------------------------------------------------- distribution & correlation

def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """Frequency distribution table with columns 下限, 上限, 频数.

    method: 'width' (equal-width bins) or 'frequency' (equal-frequency bins).
    """
    values = _numeric_values(df, column)
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    if method == "width":
        counts, edges = np.histogram(values.to_numpy(), bins=bins)
    elif method == "frequency":
        edges = np.unique(np.quantile(values.to_numpy(), np.linspace(0, 1, bins + 1)))
        if len(edges) < 2:
            raise ValueError("数据取值过于集中，无法进行等频分箱。")
        counts, edges = np.histogram(values.to_numpy(), bins=edges)
    else:
        raise ValueError("分箱方式必须为 width 或 frequency。")
    return pd.DataFrame({
        "下限": [float(edges[i]) for i in range(len(counts))],
        "上限": [float(edges[i + 1]) for i in range(len(counts))],
        "频数": [int(c) for c in counts],
    })


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix between numerical fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个字段。")
    for col in columns:
        _numeric_values(df, col)
    data = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    return data.corr(method=method)
