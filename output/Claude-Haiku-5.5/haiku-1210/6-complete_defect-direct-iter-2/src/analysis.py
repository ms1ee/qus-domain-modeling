"""Statistical analysis: IQR outliers, descriptive statistics, distribution, correlation."""
import numpy as np
import pandas as pd

FREQUENCY_METHODS = ("width", "frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _require_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame")
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def is_numeric_column(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _require_numeric(df, column):
    _require_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段")


def _to_python(value):
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, AttributeError):
            return value
    return value


def iqr_bounds(series, k=1.5):
    """Return (lower, upper, q1, q3, iqr) using the IQR rule with factor k."""
    values = series.dropna().astype(float)
    if values.empty:
        nan = float("nan")
        return nan, nan, nan, nan, nan
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr, q1, q3, iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value lies outside the IQR bounds."""
    _require_numeric(df, column)
    lower, upper, _, _, _ = iqr_bounds(df[column])
    values = df[column]
    mask = (values < lower) | (values > upper)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics for a numerical or categorical column."""
    _require_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        values = series.dropna().astype(float)
        if values.empty:
            nan = float("nan")
            return {"mean": nan, "median": nan, "std": nan, "range": nan,
                    "quartiles": {"25%": nan, "75%": nan}}
        std = float(values.std()) if len(values) > 1 else float("nan")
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

    non_null = series.dropna()
    value_counts = non_null.value_counts(sort=True, dropna=True)
    counts = {_to_python(k): int(v) for k, v in value_counts.items()}
    total = sum(counts.values())
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency table of a numerical column using equal-width or equal-frequency bins."""
    _require_numeric(df, column)
    if method not in FREQUENCY_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    series = df[column].dropna().astype(float)
    if series.empty:
        raise ValueError("该字段没有有效数值，无法分箱")
    if method == "width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率(%)"] = (table["频数"] / total * 100).round(2)
    table["累计频数"] = np.cumsum(table["频数"].values).astype(int)
    table["累计频率(%)"] = (table["累计频数"] / total * 100).round(2)
    return table


def correlation_matrix(df, columns, method="pearson"):
    """Correlation matrix among numerical columns (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关分析至少需要两个数值字段")
    for col in columns:
        _require_numeric(df, col)
    return df[columns].astype(float).corr(method=method)
