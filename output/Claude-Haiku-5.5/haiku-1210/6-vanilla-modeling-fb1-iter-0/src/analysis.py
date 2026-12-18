"""Statistical analysis: IQR outlier detection, descriptive statistics, distributions and correlations."""
import pandas as pd

from utils import is_numeric_column, to_numeric_series


def iqr_bounds(df: pd.DataFrame, column: str) -> tuple:
    """Return (lower, upper) IQR fence values: Q1 - 1.5*IQR and Q3 + 1.5*IQR."""
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值，无法计算IQR。")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in `column` lies outside the IQR fences."""
    lower, upper = iqr_bounds(df, column)
    values = to_numeric_series(df[column])
    mask = ((values < lower) | (values > upper)).fillna(False).to_numpy(dtype=bool)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics.
    Numeric: mean, median, std, range, quartiles {"25%", "75%"}.
    Categorical: counts, frequencies, mode, unique_count."""
    series = df[column]
    if is_numeric_column(series):
        values = to_numeric_series(series).dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值。")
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

    non_null = series.dropna()
    total = len(non_null)
    counts = non_null.value_counts()
    counts_dict = {key: int(value) for key, value in counts.items()}
    frequencies = {key: value / total for key, value in counts_dict.items()} if total else {}
    mode = str(counts.index[0]) if not counts.empty else ""
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "width", bins: int = 10) -> pd.DataFrame:
    """Frequency distribution table. method: 'width' (equal-width) or 'frequency' (equal-frequency)."""
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值，无法生成频数分布。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("不支持的分箱方式。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": [round(c / total, 4) if total else 0.0 for c in counts.values],
        "累计频数": cumulative.values.astype(int),
        "累计频率": [round(c / total, 4) if total else 0.0 for c in cumulative.values],
    })


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix among numeric fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("不支持的相关系数方法。")
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要两个字段。")
    data = pd.DataFrame({column: to_numeric_series(df[column]) for column in columns})
    return data.corr(method=method).round(4)
