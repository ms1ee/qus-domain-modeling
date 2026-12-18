"""Statistical analysis: outlier detection, normalization, descriptive statistics,
frequency distribution and correlation."""
import pandas as pd

ZSCORE_SUFFIX = "_标准化"
OUTLIER_FLAG_SUFFIX = "_是否异常"


class AnalysisError(ValueError):
    """Raised when an analysis cannot be performed on the given data."""


def _require_column(df, column):
    if column not in df.columns:
        raise AnalysisError(f"字段不存在：{column}")


def _numeric_values(df, column):
    _require_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    if values.dropna().empty:
        raise AnalysisError(f"字段 {column} 中没有可用于计算的数值。")
    return values


def iqr_bounds(values):
    """Return (lower_bound, upper_bound) using the IQR rule with factor 1.5."""
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    values = _numeric_values(df, column)
    lower, upper = iqr_bounds(values)
    mask = (values < lower) | (values > upper)
    return df.loc[mask].copy()


def mark_outliers(df, column):
    """Return a copy of df with a boolean flag column marking IQR outliers."""
    values = _numeric_values(df, column)
    lower, upper = iqr_bounds(values)
    result = df.copy()
    result[f"{column}{OUTLIER_FLAG_SUFFIX}"] = (values < lower) | (values > upper)
    return result


def replace_outliers(df, column, handling):
    """Handle IQR outliers.

    handling: "clip" (replace with the bounds), "median" (replace with the median),
              "nan" (replace with missing values).
    The column is converted to numeric.
    """
    values = _numeric_values(df, column)
    lower, upper = iqr_bounds(values)
    mask = (values < lower) | (values > upper)
    result = df.copy()
    if handling == "clip":
        treated = values.clip(lower, upper)
    elif handling == "median":
        treated = values.mask(mask, values.median())
    elif handling == "nan":
        treated = values.mask(mask)
    else:
        raise AnalysisError(f"不支持的异常值处理方式：{handling}")
    result[column] = treated
    return result


def zscore_normalize(df, column):
    """Z-score normalization. Returns (result_df, mean, standard_deviation).

    The result contains a new column named <column>_标准化.
    """
    values = _numeric_values(df, column)
    mean = float(values.mean())
    std = float(values.std())
    if pd.isna(std) or std == 0:
        raise AnalysisError("字段标准差为 0 或有效数据不足，无法进行 Z-score 标准化。")
    result = df.copy()
    result[f"{column}{ZSCORE_SUFFIX}"] = (values - mean) / std
    return result, mean, std


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column: keys "mean", "median", "std", "range", "quartiles" (dict "25%", "75%").
    Categorical column: keys "counts", "frequencies", "mode", "unique_count".
    """
    _require_column(df, column)
    series = df[column]
    is_numeric = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
    if is_numeric:
        values = series.dropna().astype(float)
        if values.empty:
            raise AnalysisError(f"字段 {column} 中没有有效数据。")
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
    values = series.dropna()
    total = len(values)
    counts_series = values.value_counts()
    counts = {key: int(count) for key, count in counts_series.items()}
    frequencies = {key: (count / total if total else 0.0) for key, count in counts.items()}
    modes = values.mode()
    mode = modes.iloc[0] if not modes.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, method="width", bins=10):
    """Frequency distribution of a numerical field.

    method: "width" (equal-width bins) or "frequency" (equal-frequency bins).
    Returns a DataFrame with columns 区间下限, 区间上限, 频数, 频率.
    """
    if not isinstance(bins, int) or bins < 1:
        raise AnalysisError("分箱数量必须为正整数。")
    values = _numeric_values(df, column).dropna()
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise AnalysisError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率"])


def correlation(df, column1, column2, method="pearson"):
    """Correlation coefficient between two numerical fields ("pearson" or "spearman")."""
    if method not in ("pearson", "spearman"):
        raise AnalysisError(f"不支持的相关系数方法：{method}")
    _require_column(df, column1)
    _require_column(df, column2)
    pair = pd.DataFrame({
        "a": pd.to_numeric(df[column1], errors="coerce"),
        "b": pd.to_numeric(df[column2], errors="coerce"),
    }).dropna()
    if len(pair) < 3:
        raise AnalysisError("有效样本不足 3 条，无法计算相关系数。")
    return float(pair["a"].corr(pair["b"], method=method))


def correlation_matrix(df, columns, method="pearson"):
    """Correlation matrix among several numerical fields."""
    if method not in ("pearson", "spearman"):
        raise AnalysisError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise AnalysisError("计算相关系数至少需要两个字段。")
    for column in columns:
        _require_column(df, column)
    numeric = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    return numeric.corr(method=method)
