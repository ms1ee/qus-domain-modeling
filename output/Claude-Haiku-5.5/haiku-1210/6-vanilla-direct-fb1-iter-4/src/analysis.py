"""Statistical analysis: outliers, descriptive statistics, distributions and correlations."""
import pandas as pd
from pandas.api import types as ptypes

from src.data_import import NUMERIC_TYPE, infer_column_type

VALID_CORR_METHODS = ("pearson", "spearman")
VALID_BIN_METHODS = ("width", "frequency")


def _check_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def ensure_numeric(df: pd.DataFrame, column) -> pd.Series:
    """Return the column as float series; raise ValueError if it cannot be numeric."""
    _check_column(df, column)
    series = df[column]
    if ptypes.is_datetime64_any_dtype(series):
        raise ValueError(f"日期字段 '{column}' 不能作为数值字段处理")
    if ptypes.is_numeric_dtype(series):
        return series.astype(float)
    numeric = pd.to_numeric(series, errors="coerce")
    if series.notna().any() and numeric.notna().sum() < series.notna().sum():
        raise ValueError(f"字段 '{column}' 包含非数值内容，不能作为数值字段处理")
    return numeric.astype(float)


def compute_iqr_bounds(series: pd.Series):
    """Return (q1, q3, lower_bound, upper_bound) based on the IQR rule."""
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """Return the rows of df whose value lies outside the IQR bounds."""
    numeric = ensure_numeric(df, column)
    _, _, lower, upper = compute_iqr_bounds(numeric)
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).to_numpy(dtype=bool)
    return df[mask].copy()


def zscore_series(series: pd.Series) -> pd.Series:
    """Z-score normalisation using the sample standard deviation."""
    numeric = series.astype(float)
    mean = numeric.mean()
    std = numeric.std(ddof=1)
    if pd.isna(std) or std == 0:
        return (numeric - mean) * 0.0
    return (numeric - mean) / std


def get_descriptive_stats(df: pd.DataFrame, column) -> dict:
    """Numeric: mean, median, std, range, quartiles.
    Categorical: counts, frequencies, mode, unique_count."""
    _check_column(df, column)
    series = df[column]
    if infer_column_type(series) == NUMERIC_TYPE:
        numeric = ensure_numeric(df, column).dropna()
        if numeric.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值")
        quartiles = numeric.quantile([0.25, 0.75])
        return {
            "mean": float(numeric.mean()),
            "median": float(numeric.median()),
            "std": float(numeric.std(ddof=1)) if len(numeric) > 1 else 0.0,
            "range": float(numeric.max() - numeric.min()),
            "quartiles": {
                "25%": float(quartiles.loc[0.25]),
                "75%": float(quartiles.loc[0.75]),
            },
        }

    non_null = series.dropna()
    total = int(len(non_null))
    counts = non_null.value_counts()
    counts_dict = {key: int(value) for key, value in counts.items()}
    frequencies = {key: (value / total if total else 0.0) for key, value in counts_dict.items()}
    mode = counts.index[0] if not counts.empty else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """Frequency distribution table with equal-width or equal-frequency binning."""
    if method not in VALID_BIN_METHODS:
        raise ValueError("分箱方式无效")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数")
    numeric = ensure_numeric(df, column).dropna()
    if numeric.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值")
    if method == "width":
        categories = pd.cut(numeric, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(numeric, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = table["频数"] / total if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    table["累计频率"] = table["累计频数"] / total if total else 0.0
    return table


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix between numeric columns."""
    if method not in VALID_CORR_METHODS:
        raise ValueError("相关系数方法无效，仅支持 pearson 或 spearman")
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段")
    sub = pd.DataFrame({c: ensure_numeric(df, c).to_numpy() for c in columns})
    return sub.corr(method=method)
