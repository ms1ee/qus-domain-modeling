"""Statistical analysis: outliers, normalization, descriptive statistics, distributions, correlations."""
import numpy as np
import pandas as pd

from data_io import is_numeric_series
from data_processor import check_column, check_numeric

OUTLIER_HANDLING_MODES = ("mark", "clip", "nan", "remove")
BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def get_iqr_bounds(df, column):
    """Return (Q1, Q3, lower_bound, upper_bound) using the IQR rule."""
    check_numeric(df, column)
    values = df[column].dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效数值。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def _outlier_mask(df, column):
    _, _, lower, upper = get_iqr_bounds(df, column)
    series = df[column]
    return (series < lower) | (series > upper)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value of column is an IQR outlier."""
    mask = _outlier_mask(df, column)
    return df[mask].copy()


def handle_outliers(df, column, handling="mark"):
    """Handle IQR outliers: mark (add flag column), clip to bounds, set NaN, or remove rows."""
    if handling not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式无效，可选：mark、clip、nan、remove。")
    _, _, lower, upper = get_iqr_bounds(df, column)
    mask = _outlier_mask(df, column)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_outlier"] = mask
    elif handling == "clip":
        result[column] = result[column].clip(lower, upper)
    elif handling == "nan":
        result.loc[mask, column] = np.nan
    else:
        result = result[~mask].copy()
    return result


def zscore_normalize(df, column):
    """Add a Z-score normalized column named '<column>_zscore'."""
    check_numeric(df, column)
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std(ddof=0)
    result = df.copy()
    if pd.isna(std) or std == 0:
        z = pd.Series(np.where(series.notna(), 0.0, np.nan), index=df.index)
    else:
        z = (series - mean) / std
    result[f"{column}_zscore"] = z
    return result


def get_descriptive_stats(df, column):
    """Descriptive statistics for numerical or categorical columns."""
    check_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段“{column}”没有有效数据。")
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
    values = series.dropna().astype(str)
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效数据。")
    counts = values.value_counts()
    total = int(counts.sum())
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """Frequency distribution of a numerical column with equal-width or equal-frequency bins."""
    check_numeric(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效，可选：equal_width、equal_frequency。")
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效数据。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(len(values))
    rows = []
    for interval, count in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "frequency": int(count),
            "frequency_ratio": float(count) / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "frequency", "frequency_ratio"])


def correlation(df, column_x, column_y, method="pearson"):
    """Correlation coefficient between two numerical fields."""
    check_numeric(df, column_x)
    check_numeric(df, column_y)
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选：pearson、spearman。")
    pair = df[[column_x, column_y]].dropna()
    if len(pair) < 2:
        raise ValueError("有效数据不足两条，无法计算相关系数。")
    value = pair[column_x].astype(float).corr(pair[column_y].astype(float), method=method)
    if pd.isna(value):
        raise ValueError("无法计算相关系数（字段可能为常数）。")
    return float(value)


def correlation_matrix(df, method="pearson", columns=None):
    """Correlation matrix of numerical fields."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选：pearson、spearman。")
    if columns is None:
        columns = [c for c in df.columns if is_numeric_series(df[c])]
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关矩阵。")
    for column in columns:
        check_numeric(df, column)
    return df[list(columns)].astype(float).corr(method=method)
