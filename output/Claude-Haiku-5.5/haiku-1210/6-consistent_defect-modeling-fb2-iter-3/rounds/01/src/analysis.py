"""Statistical analysis: metadata, outliers, descriptive statistics, distributions."""
import re

import numpy as np
import pandas as pd

CATEGORY_MAX_DISTINCT = 10
DATE_PATTERN = re.compile(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}([ T]\d{1,2}:\d{2}(:\d{2})?)?$")


def label_of(value):
    """Readable string label of a value (1.0 -> '1')."""
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def is_numeric_column(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def detect_data_type(series):
    """Return 'numerical', 'date' or 'text'."""
    if is_numeric_column(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    values = series.dropna()
    if values.empty:
        return "text"
    sample = values.astype(str).str.strip().head(200)
    if sample.map(lambda v: bool(DATE_PATTERN.match(v))).all():
        return "date"
    return "text"


def is_categorical_field(series):
    """Numerical fields with at most 10 distinct values are categorical."""
    return is_numeric_column(series) and series.nunique(dropna=True) <= CATEGORY_MAX_DISTINCT


def field_metadata(df):
    """Metadata of every field: name, data type, missing ratio, distinct count, categorical flag."""
    rows = []
    total = len(df)
    for col in df.columns:
        series = df[col]
        missing_ratio = float(series.isna().mean()) if total else 0.0
        rows.append({
            "name": str(col),
            "dataType": detect_data_type(series),
            "missingRatio": round(missing_ratio, 4),
            "distinctValueCount": int(series.nunique(dropna=True)),
            "isCategorical": is_categorical_field(series),
        })
    return rows


def missing_record_stats(df):
    """Missing value statistics on the record dimension only."""
    total = len(df)
    missing_per_row = df.isna().sum(axis=1)
    missing_records = int((missing_per_row > 0).sum())
    distribution = {int(k): int(v) for k, v in missing_per_row.value_counts().sort_index().items()}
    return {
        "total_records": total,
        "complete_records": total - missing_records,
        "missing_records": missing_records,
        "missing_record_ratio": round(missing_records / total, 4) if total else 0.0,
        "missing_count_distribution": distribution,
    }


def _require_numeric(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段")


# ---------------------------------------------------------------- outliers
def iqr_bounds(series):
    """Lower and upper fence of the IQR rule."""
    clean = series.dropna()
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def iqr_outlier_mask(df, column):
    _require_numeric(df, column)
    series = df[column]
    if series.dropna().empty:
        return pd.Series(False, index=df.index)
    lower, upper = iqr_bounds(series)
    return ((series < lower) | (series > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value lies outside the IQR fences."""
    mask = iqr_outlier_mask(df, column)
    return df[mask].copy()


def zscore_series(series):
    """Z-score normalisation (population standard deviation)."""
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(series.notna(), 0.0, np.nan), index=series.index)
    return (series - mean) / std


def zscore_bounds(series, threshold):
    mean = float(series.mean())
    std = float(series.std(ddof=0))
    return mean - threshold * std, mean + threshold * std


def zscore_outlier_mask(df, column, threshold):
    _require_numeric(df, column)
    z = zscore_series(df[column]).abs()
    return (z > threshold).fillna(False).astype(bool)


def detect_outliers_zscore(df, column, threshold):
    mask = zscore_outlier_mask(df, column, threshold)
    return df[mask].copy()


# ------------------------------------------------------ descriptive statistics
def get_descriptive_stats(df, column):
    """Descriptive statistics of a field.

    Numerical field: keys "mean", "median", "std", "range", "quartiles"
        ({"25%", "75%"}). If the field is also categorical (at most 10 distinct
        values) the categorical keys below are included as well.
    Categorical field (and text fields): keys "counts", "frequencies"
        (dict value -> number), "mode", "unique_count".
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    series = df[column]
    clean = series.dropna()
    if clean.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据")

    result = {}
    numeric = is_numeric_column(series)
    if numeric:
        std = clean.std()
        result.update({
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(std) if pd.notna(std) else 0.0,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        })
        if clean.nunique() > CATEGORY_MAX_DISTINCT:
            return result

    counts_series = clean.value_counts(sort=True)
    total = int(counts_series.sum())
    result.update({
        "counts": {label_of(k): int(v) for k, v in counts_series.items()},
        "frequencies": {label_of(k): round(float(v) / total, 6)
                        for k, v in counts_series.items()},
        "mode": label_of(counts_series.index[0]),
        "unique_count": int(counts_series.size),
    })
    return result


# ------------------------------------------------------------- distributions
def frequency_distribution(df, column, method="width", bins=10):
    """Frequency table of a numerical field.

    method: 'width' (equal-width bins) or 'frequency' (equal-frequency bins).
    """
    _require_numeric(df, column)
    clean = df[column].dropna()
    if clean.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据")
    if method == "width":
        cut = pd.cut(clean, bins=bins, include_lowest=True)
    elif method == "frequency":
        cut = pd.qcut(clean, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式只能是 width 或 frequency")
    counts = cut.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": round(float(count) / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows)


def correlation_matrix(df, columns, method="pearson"):
    """Correlation matrix of the given numerical fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能是 pearson 或 spearman")
    if len(columns) < 2:
        raise ValueError("至少需要选择2个数值字段")
    for col in columns:
        _require_numeric(df, col)
    return df[columns].corr(method=method)


def split_by_field(df, column):
    """Split df by the values of a field. Returns {label: DataFrame}."""
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    keys = df[column].map(lambda v: "空值" if pd.isna(v) else label_of(v))
    return {label: df[keys == label].copy() for label in keys.unique()}
