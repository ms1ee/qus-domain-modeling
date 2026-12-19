"""Statistical analysis: field metadata, IQR outliers, descriptive statistics,
frequency distribution and correlation."""
import pandas as pd

CATEGORICAL_DISTINCT_LIMIT = 10
IQR_MULTIPLIER = 1.5
FREQUENCY_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _native(value):
    """Convert numpy scalars to native Python values."""
    return value.item() if hasattr(value, "item") else value


def classify_field(series):
    """Return (dataType, isCategorical).

    dataType is one of 'numerical', 'text', 'date'. Numerical fields with no more
    than 10 distinct values are categorical. Text fields are never categorical.
    """
    if pd.api.types.is_bool_dtype(series):
        return "text", False
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date", False
    if pd.api.types.is_numeric_dtype(series):
        distinct = int(series.nunique(dropna=True))
        return "numerical", distinct <= CATEGORICAL_DISTINCT_LIMIT
    return "text", False


def get_field_metadata(df):
    """Return a list of metadata dicts, one per field."""
    rows = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        data_type, is_categorical = classify_field(series)
        missing = float(series.isna().sum()) / total if total else 0.0
        rows.append({
            "name": str(column),
            "dataType": data_type,
            "missingValueProportion": missing,
            "distinctValueCount": int(series.nunique(dropna=True)),
            "isCategorical": bool(is_categorical),
        })
    return rows


def _require_numeric(df, column):
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在")
    series = df[column]
    if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值类型，该操作仅适用于数值字段")


def iqr_bounds(series):
    """Return (lower_bound, upper_bound) computed with the IQR rule."""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return float("nan"), float("nan")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    _require_numeric(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    lower, upper = iqr_bounds(values)
    if pd.isna(lower):
        return df.iloc[0:0].copy()
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def _numeric_stats(series):
    values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    if values.empty:
        nan = float("nan")
        return {"mean": nan, "median": nan, "std": nan, "range": nan,
                "quartiles": {"25%": nan, "75%": nan}}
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


def _categorical_stats(series):
    non_null = series.dropna()
    total = int(len(non_null))
    counts_series = non_null.value_counts()
    counts = {_native(k): int(v) for k, v in counts_series.items()}
    frequencies = {_native(k): (int(v) / total if total else 0.0)
                   for k, v in counts_series.items()}
    mode = _native(counts_series.index[0]) if len(counts_series) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def get_descriptive_stats(df, column):
    """Descriptive statistics for one field.

    Numerical fields always return keys:
        mean, median, std, range, quartiles ({"25%": .., "75%": ..}).
    Categorical fields (numeric with 10 or fewer distinct values) and text fields
    additionally (or only, for text) return keys:
        counts, frequencies (dict value -> number), mode, unique_count.
    """
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在")
    series = df[column]
    data_type, is_categorical = classify_field(series)

    if data_type == "numerical":
        result = _numeric_stats(series)
        if is_categorical:
            result.update(_categorical_stats(series))
        return result
    return _categorical_stats(series)


def frequency_distribution(df, column, method="equal_width", bins=10):
    """Frequency table of a numerical field using equal-width or equal-frequency bins."""
    _require_numeric(df, column)
    if method not in FREQUENCY_METHODS:
        raise ValueError(f"不支持的分箱方式: {method}")
    values = pd.to_numeric(df[column], errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有可用的数值数据")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    grouped = categories.value_counts(sort=False)
    rows = [{"lowerBound": float(interval.left),
             "upperBound": float(interval.right),
             "count": int(count)}
            for interval, count in grouped.items()]
    return pd.DataFrame(rows, columns=["lowerBound", "upperBound", "count"])


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix among the given numerical fields."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要选择 2 个字段")
    for column in columns:
        _require_numeric(df, column)
    subset = df[list(columns)].apply(pd.to_numeric, errors="coerce")
    return subset.corr(method=method)
