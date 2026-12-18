"""Statistical analysis, outlier detection and correlation functions."""

from typing import List, Sequence, Tuple

import pandas as pd

SUPPORTED_CORRELATION_METHODS = ("pearson", "spearman")


def check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def is_numeric_series(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _numeric_values(df: pd.DataFrame, column: str) -> pd.Series:
    check_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def _require_numeric(df: pd.DataFrame, column: str) -> pd.Series:
    check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    return _numeric_values(df, column)


# ---------------------------------------------------------------------------
# Descriptive statistics
# ---------------------------------------------------------------------------

def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Return descriptive statistics.

    Numerical column keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column keys: counts, frequencies, mode, unique_count.
    """
    check_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值。")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    values = series.dropna().astype(str)
    counts = values.value_counts()
    counts_dict = {str(k): int(v) for k, v in counts.items()}
    total = sum(counts_dict.values())
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    mode = next(iter(counts_dict)) if counts_dict else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts_dict),
    }


# ---------------------------------------------------------------------------
# Outlier detection
# ---------------------------------------------------------------------------

def iqr_bounds(df: pd.DataFrame, column: str, multiplier: float = 1.5) -> Tuple[float, float]:
    values = _require_numeric(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - multiplier * iqr), float(q3 + multiplier * iqr)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value lies outside the IQR fences."""
    series = _numeric_values(df, column)
    lower, upper = iqr_bounds(df, column)
    mask = (series < lower) | (series > upper)
    return df[mask.astype(bool)].copy()


def zscore_values(df: pd.DataFrame, column: str) -> pd.Series:
    """Return Z-score normalised values (population std)."""
    series = _require_numeric(df, column)
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        return series.map(lambda v: v if pd.isna(v) else 0.0)
    return (series - mean) / std


def zscore_bounds(df: pd.DataFrame, column: str, threshold: float) -> Tuple[float, float]:
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = _require_numeric(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    mean = values.mean()
    std = values.std(ddof=0)
    return float(mean - threshold * std), float(mean + threshold * std)


def zscore_outliers(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    z = zscore_values(df, column)
    mask = z.abs() > threshold
    return df[mask.astype(bool)].copy()


def zscore_normalize(df: pd.DataFrame, column: str, new_column: str = None) -> pd.DataFrame:
    result = df.copy()
    name = new_column or f"{column}_zscore"
    result[name] = zscore_values(df, column)
    return result


def handle_outliers(df: pd.DataFrame, column: str, method: str, handling: str,
                    threshold: float = None) -> pd.DataFrame:
    """Handle outliers.

    method: "iqr" (threshold = IQR multiplier) or "zscore" (threshold required).
    handling: "mark" (add marker column), "replace" (median),
              "clip" (cap at bounds), "delete" (remove rows).
    """
    series = _require_numeric(df, column)
    if method == "iqr":
        lower, upper = iqr_bounds(df, column, threshold if threshold else 1.5)
    elif method == "zscore":
        if threshold is None:
            raise ValueError("Z-score 方法需要指定阈值。")
        lower, upper = zscore_bounds(df, column, threshold)
    else:
        raise ValueError(f"不支持的异常值检测方法：{method}")

    mask = ((series < lower) | (series > upper)).astype(bool)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_是否异常"] = mask
    elif handling == "replace":
        median = series[~mask].median()
        result[column] = series.where(~mask, median)
    elif handling == "clip":
        result[column] = series.clip(lower, upper)
    elif handling == "delete":
        result = df[~mask].copy()
    else:
        raise ValueError(f"不支持的异常值处理方式：{handling}")
    return result


# ---------------------------------------------------------------------------
# Distribution and correlation
# ---------------------------------------------------------------------------

def frequency_distribution(df: pd.DataFrame, column: str, method: str = "width",
                           bins: int = 10) -> pd.DataFrame:
    """Frequency distribution table using equal-width or equal-frequency binning."""
    values = _require_numeric(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    if bins < 1:
        raise ValueError("分箱数量必须大于 0。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(c) for c in counts.values],
        "频率": [(int(c) / total if total else 0.0) for c in counts.values],
    })
    result["累计频率"] = result["频率"].cumsum()
    return result


def correlation(df: pd.DataFrame, column1: str, column2: str, method: str = "pearson") -> float:
    if method not in SUPPORTED_CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    a = _require_numeric(df, column1)
    b = _require_numeric(df, column2)
    pair = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本少于 3 条，无法计算相关系数。")
    value = pair["a"].corr(pair["b"], method=method)
    if pd.isna(value):
        raise ValueError("相关系数无法计算（字段可能为常数）。")
    return float(value)


def correlation_matrix(df: pd.DataFrame, columns: Sequence[str],
                       method: str = "pearson") -> pd.DataFrame:
    if method not in SUPPORTED_CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("计算相关矩阵至少需要两个数值字段。")
    data = pd.DataFrame({c: _require_numeric(df, c) for c in columns})
    return data.corr(method=method)


def numeric_columns(df: pd.DataFrame) -> List[str]:
    return [c for c in df.columns if is_numeric_series(df[c])]
