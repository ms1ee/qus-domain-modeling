"""Statistical analysis utilities: outlier detection, descriptive statistics,
Z-score normalization, frequency distribution and correlation analysis."""

import pandas as pd


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def is_numeric_series(series) -> bool:
    """Return True when the series holds numerical data (booleans excluded)."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _numeric_values(df, column) -> pd.Series:
    _require_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(df, column):
    """Return (lower_bound, upper_bound) computed with the 1.5 * IQR rule."""
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法计算 IQR 边界。")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """Return the rows of df whose value in `column` lies outside the IQR bounds."""
    lower, upper = iqr_bounds(df, column)
    values = _numeric_values(df, column)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def get_descriptive_stats(df, column) -> dict:
    """Descriptive statistics.

    Numerical column: keys "mean", "median", "std", "range", "quartiles"
        (dict with keys "25%", "75%").
    Categorical column: keys "counts", "frequencies", "mode", "unique_count".
    """
    _require_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            nan = float("nan")
            return {
                "mean": nan,
                "median": nan,
                "std": nan,
                "range": nan,
                "quartiles": {"25%": nan, "75%": nan},
            }
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    non_null = series.dropna()
    total = len(non_null)
    value_counts = non_null.value_counts()
    counts = {key: int(value) for key, value in value_counts.items()}
    frequencies = {key: (value / total if total else 0.0) for key, value in counts.items()}
    modes = non_null.mode()
    mode = modes.iloc[0] if not modes.empty else None
    if mode is not None and hasattr(mode, "item"):
        mode = mode.item()
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def zscore_normalize(df, column) -> pd.DataFrame:
    """Append a Z-score column named f"{column}_zscore" (population std)."""
    values = _numeric_values(df, column)
    mean = values.mean()
    std = values.std(ddof=0)
    result = df.copy()
    target = f"{column}_zscore"
    if pd.isna(std) or std == 0:
        result[target] = values.where(values.isna(), 0.0)
    else:
        result[target] = (values - mean) / std
    return result


def frequency_distribution(df, column, method="width", bins=10) -> pd.DataFrame:
    """Frequency table of a numerical field.

    method: "width" for equal-width binning, "frequency" for equal-frequency binning.
    """
    if method not in ("width", "frequency"):
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    frequencies = [(int(c) / total if total else 0.0) for c in counts.values]
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": [int(c) for c in counts.values],
        "频率": frequencies,
    })


def correlation_matrix(df, method="pearson") -> pd.DataFrame:
    """Correlation matrix among numerical fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    numeric_columns = [c for c in df.columns if is_numeric_series(df[c])]
    if len(numeric_columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return df[numeric_columns].corr(method=method)
