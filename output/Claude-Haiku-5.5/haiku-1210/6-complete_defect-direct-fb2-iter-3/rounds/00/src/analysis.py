"""Statistical analysis utilities.

Covers column type inference, field metadata, descriptive statistics,
IQR outlier detection, frequency distribution and correlation analysis.
"""

import warnings

import pandas as pd

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"

TYPE_LABELS = {
    NUMERICAL: "数值型",
    CATEGORICAL: "分类型",
    DATE: "日期型",
}

IQR_MULTIPLIER = 1.5


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def to_numeric_series(series):
    """Convert a series to float values; non-convertible entries become NaN."""
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    cleaned = series.astype(str).str.replace(",", "", regex=False).str.strip()
    cleaned = cleaned.where(series.notna())
    return pd.to_numeric(cleaned, errors="coerce")


def infer_column_type(series):
    """Infer whether a column is numerical, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL

    values = series.dropna()
    if values.empty:
        return CATEGORICAL
    sample = values.astype(str).str.strip().head(200)

    try:
        pd.to_numeric(sample, errors="raise")
        return NUMERICAL
    except (ValueError, TypeError):
        pass

    try:
        if sample.str.contains(r"\d", regex=True).all():
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                pd.to_datetime(sample, errors="raise")
            return DATE
    except (ValueError, TypeError, OverflowError):
        pass

    return CATEGORICAL


def field_metadata(df):
    """Return a DataFrame describing each field: name, type, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[infer_column_type(df[col])],
            "缺失数量": missing,
            "缺失比例": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例"])


def iqr_bounds(df, column):
    """Return (lower, upper) IQR fence values for a numerical column."""
    _check_column(df, column)
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效的数值数据。")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    lower = float(q1 - IQR_MULTIPLIER * iqr)
    upper = float(q3 + IQR_MULTIPLIER * iqr)
    return lower, upper


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR fences."""
    lower, upper = iqr_bounds(df, column)
    values = to_numeric_series(df[column])
    mask = (values < lower) | (values > upper)
    mask = mask.fillna(False).astype(bool)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics for a column.

    Numerical column keys: "mean", "median", "std", "range", "quartiles"
        (quartiles is a dict with keys "25%" and "75%").
    Categorical column keys: "counts", "frequencies", "mode", "unique_count".
    """
    _check_column(df, column)
    series = df[column]

    if infer_column_type(series) == NUMERICAL:
        values = to_numeric_series(series).dropna()
        if values.empty:
            raise ValueError(f"字段“{column}”没有有效的数值数据。")
        q25 = float(values.quantile(0.25))
        q75 = float(values.quantile(0.75))
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q25, "75%": q75},
        }

    values = series.dropna()
    counts = values.value_counts()
    total = int(counts.sum())
    counts_dict = {k: int(v) for k, v in counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    mode = counts.index[0] if len(counts) else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="equal_width"):
    """Frequency distribution table using equal-width or equal-frequency binning."""
    _check_column(df, column)
    if bins < 2:
        raise ValueError("分箱数量至少为 2。")
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效的数值数据。")

    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率"] = result["频数"] / total if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df, method="pearson", columns=None):
    """Correlation coefficient matrix between numerical fields (Pearson or Spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")

    if columns is None:
        columns = [c for c in df.columns if infer_column_type(df[c]) == NUMERICAL]
    else:
        for c in columns:
            _check_column(df, c)

    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")

    numeric = pd.DataFrame({str(c): to_numeric_series(df[c]) for c in columns})
    corr = numeric.corr(method=method).round(4)
    corr.index.name = "字段"
    return corr.reset_index()
