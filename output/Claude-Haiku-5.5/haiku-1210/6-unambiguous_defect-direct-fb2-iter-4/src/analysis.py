"""Statistical analysis: descriptive statistics, frequency distribution,
correlation coefficients and IQR-based outlier detection."""
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype


def check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("输入数据必须为 pandas.DataFrame。")
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def is_numeric_column(series):
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def require_numeric(df, column):
    check_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def iqr_bounds(series, factor=1.5):
    """Return (lower, upper) bounds of the IQR rule: Q1 - k*IQR, Q3 + k*IQR."""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("字段没有有效数值，无法计算IQR。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - factor * iqr, q3 + factor * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` lies outside the IQR bounds."""
    require_numeric(df, column)
    series = df[column]
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column -> {"mean", "median", "std" (sample), "range", "quartiles": {"25%", "75%"}}
    Categorical column -> {"counts", "frequencies" (ratio), "mode", "unique_count"}
        "mode": the most frequent value when there is exactly one mode,
                otherwise a list of all modes (ties).
    """
    check_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("字段没有有效数值，无法计算描述性统计。")
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }

    valid = series.dropna()
    total = len(valid)
    value_counts = valid.value_counts(dropna=True)
    counts = {key: int(cnt) for key, cnt in value_counts.items()}
    frequencies = {key: (cnt / total if total else 0.0) for key, cnt in counts.items()}
    modes = list(valid.mode(dropna=True).tolist())
    mode_value = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table of a numeric column.

    method: "width" for equal-width bins (pd.cut), "frequency" for equal-frequency bins (pd.qcut).
    """
    require_numeric(df, column)
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为不小于 1 的整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("字段没有有效数值，无法生成频数分布。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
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


def correlation_matrix(df, columns, method="pearson"):
    """Correlation matrix among numeric columns (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("相关系数计算至少需要 2 个字段。")
    for col in columns:
        require_numeric(df, col)
    return df[list(columns)].astype(float).corr(method=method)
