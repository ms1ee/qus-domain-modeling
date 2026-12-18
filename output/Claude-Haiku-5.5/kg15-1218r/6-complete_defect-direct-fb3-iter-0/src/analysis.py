"""Statistical analysis, descriptive statistics, distribution analysis and outlier detection."""

import warnings

import numpy as np
import pandas as pd


def to_native(value):
    """Convert numpy scalar types to built-in Python types."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def check_column(df, column):
    """Validate that df is a DataFrame and that it contains the given column."""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型")
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def is_numeric_column(df, column):
    """Return True when the column holds numerical (non-boolean) values."""
    series = df[column]
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def numeric_values(df, column):
    """Return the non-missing values of a numerical column."""
    check_column(df, column)
    if not is_numeric_column(df, column):
        raise ValueError(f"字段 '{column}' 不是数值型字段")
    values = df[column].dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 中没有有效的数值")
    return values


def iqr_bounds(df, column):
    """Compute Q1, Q3, IQR and the outlier fences (1.5 * IQR rule)."""
    values = numeric_values(df, column)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return {
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower": q1 - 1.5 * iqr,
        "upper": q3 + 1.5 * iqr,
    }


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR fences."""
    bounds = iqr_bounds(df, column)
    series = df[column]
    mask = series.lt(bounds["lower"]) | series.gt(bounds["upper"])
    return df[mask]


def get_descriptive_stats(df, column):
    """
    Descriptive statistics.

    Numerical column: mean, median, std, range, quartiles ({"25%": .., "75%": ..}).
    Categorical column: counts, frequencies, mode, unique_count.
    """
    check_column(df, column)
    if is_numeric_column(df, column):
        values = numeric_values(df, column)
        quartiles = values.quantile([0.25, 0.75])
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.loc[0.25]),
                "75%": float(quartiles.loc[0.75]),
            },
        }

    values = df[column].dropna()
    counts = values.value_counts(dropna=True)
    total = int(counts.sum())
    counts_dict = {to_native(k): int(v) for k, v in counts.items()}
    frequencies = {
        to_native(k): (int(v) / total if total else 0.0) for k, v in counts.items()
    }
    mode = to_native(counts.index[0]) if len(counts) else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """
    Frequency distribution table for a numerical column.

    method: "width" for equal-width bins, "frequency" for equal-frequency bins.
    """
    values = numeric_values(df, column)
    if not isinstance(bins, int) or isinstance(bins, bool) or bins < 1:
        raise ValueError("分箱数必须为不小于 1 的整数")
    if method == "width":
        categories = pd.cut(values, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须为 width(等宽) 或 frequency(等频)")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = table["频数"] / total if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix among numerical columns (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段")
    for column in columns:
        numeric_values(df, column)
    sub = df[columns].apply(pd.to_numeric, errors="coerce")
    return sub.corr(method=method).round(4)


def classify_column(series):
    """Classify a column as 数值型 / 分类型 / 日期型."""
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    sample = series.dropna().head(30)
    if sample.empty:
        return "分类型"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pd.to_datetime(sample.astype(str), errors="raise")
    except Exception:
        return "分类型"
    return "日期型"


def get_field_metadata(df):
    """Return a DataFrame describing each field: type, counts and missing ratio."""
    rows = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "字段": str(column),
            "数据类型": classify_column(series),
            "原始类型": str(series.dtype),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": (missing / total) if total else 0.0,
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows)
