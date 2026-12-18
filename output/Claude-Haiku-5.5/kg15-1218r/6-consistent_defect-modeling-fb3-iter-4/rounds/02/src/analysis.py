"""Field profiling, descriptive statistics, distribution analysis, correlation and outlier detection."""

import re
import warnings

import pandas as pd

NUMERICAL = "numerical"
TEXT = "text"
DATE = "date"
CATEGORICAL_DISTINCT_LIMIT = 10
TYPE_LABELS = {NUMERICAL: "数值", TEXT: "文本", DATE: "日期"}
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")
NA_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "#n/a"}
THOUSANDS_PATTERN = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")


def _is_object_like(series):
    return pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)


def _fix_value(value):
    if isinstance(value, str):
        stripped = value.strip().replace("\u00a0", " ").strip()
        if stripped.lower() in NA_TOKENS:
            return None
        if THOUSANDS_PATTERN.match(stripped):
            return stripped.replace(",", "")
        return stripped
    return value


def normalize_values(series):
    """Strip string values, drop thousands separators in numbers, and turn missing-value tokens into missing."""
    if not _is_object_like(series):
        return series
    return series.map(_fix_value)


def to_numeric(series):
    """Convert a series to numbers; values that cannot be converted become NaN."""
    return pd.to_numeric(normalize_values(series), errors="coerce")


def _label(value):
    """Return a readable string label for a value (integral floats without '.0')."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _all_convertible_to_numeric(non_null):
    if pd.api.types.is_numeric_dtype(non_null):
        return True
    return bool(pd.to_numeric(non_null, errors="coerce").notna().all())


def _all_convertible_to_date(non_null):
    sample = non_null.astype(str).head(200)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
    except (ValueError, TypeError, OverflowError):
        return False
    return bool(parsed.notna().all())


def infer_data_type(series):
    """Return the data type of a field: 'numerical', 'date' or 'text'.

    Text fields are never treated as categorical.
    """
    if pd.api.types.is_bool_dtype(series):
        return TEXT
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    non_null = normalize_values(series).dropna()
    if non_null.empty:
        return TEXT
    if _all_convertible_to_numeric(non_null):
        return NUMERICAL
    if _all_convertible_to_date(non_null):
        return DATE
    return TEXT


def missing_mask(df):
    """Boolean DataFrame marking missing cells (NaN/None or missing-value tokens)."""
    mask = df.isna().copy()
    for column in df.columns:
        series = df[column]
        if _is_object_like(series):
            blank = series.map(
                lambda v: isinstance(v, str) and v.strip().lower() in NA_TOKENS
            ).astype(bool)
            mask[column] = mask[column] | blank
    return mask


def record_missing_statistic(df):
    """Missing value statistics by record dimension."""
    total = len(df)
    missing_records = int(missing_mask(df).any(axis=1).sum())
    return {
        "total_records": total,
        "missing_record_count": missing_records,
        "missing_proportion": (missing_records / total) if total else 0.0,
    }


def profile_fields(df):
    """Metadata for every field: name, data type, distinct count, categorical flag, missing proportion."""
    mask = missing_mask(df)
    total = len(df)
    profiles = []
    for column in df.columns:
        series = df[column]
        data_type = infer_data_type(series)
        distinct = int(normalize_values(series).dropna().nunique())
        missing_count = int(mask[column].sum())
        profiles.append({
            "name": str(column),
            "data_type": data_type,
            "distinct_count": distinct,
            "is_categorical": data_type == NUMERICAL and distinct <= CATEGORICAL_DISTINCT_LIMIT,
            "missing_count": missing_count,
            "missing_proportion": (missing_count / total) if total else 0.0,
        })
    return profiles


def numeric_columns(df):
    """Names of fields whose data type is numerical."""
    return [c for c in df.columns if infer_data_type(df[c]) == NUMERICAL]


def get_numeric_series(df, column):
    """Return the column as float values (non-numeric entries become NaN)."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if infer_data_type(series) != NUMERICAL:
        raise ValueError(f"字段“{column}”不是数值字段。")
    return to_numeric(series).astype(float)


def compute_iqr_bounds(series):
    """Return (q1, q3, lower_bound, upper_bound) using the 1.5 * IQR rule."""
    values = pd.Series(series).dropna().astype(float)
    if values.empty:
        raise ValueError("没有有效数值，无法计算四分位距。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def iqr_outlier_mask(df, column):
    """Boolean Series that is True for IQR outliers of a numerical column."""
    numbers = get_numeric_series(df, column)
    _, _, lower, upper = compute_iqr_bounds(numbers)
    return (numbers < lower) | (numbers > upper)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = iqr_outlier_mask(df, column)
    return df.loc[mask].copy()


def zscore_series(numbers):
    """Z-score normalization of a float series (population standard deviation)."""
    values = numbers.astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=values.index).where(values.notna())
    return (values - mean) / std


def zscore_outlier_mask(numbers, threshold):
    """True where |z-score| exceeds the threshold."""
    z = zscore_series(numbers)
    return (z.abs() > threshold).fillna(False).astype(bool)


def _numerical_stats(numbers):
    q1 = float(numbers.quantile(0.25))
    q3 = float(numbers.quantile(0.75))
    std = float(numbers.std(ddof=1)) if len(numbers) > 1 else 0.0
    return {
        "mean": float(numbers.mean()),
        "median": float(numbers.median()),
        "std": std,
        "range": float(numbers.max() - numbers.min()),
        "quartiles": {"25%": q1, "75%": q3},
    }


def _categorical_stats(values):
    total = len(values)
    labels = values.map(_label)
    counts_series = labels.value_counts()
    counts = {str(k): int(v) for k, v in counts_series.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical field: always returns 'mean', 'median', 'std', 'range', 'quartiles'
    ({'25%', '75%'}). If the field has 10 or fewer distinct values it is also
    categorical, so 'counts', 'frequencies', 'mode', 'unique_count' are added.
    Text and date fields return the categorical keys only.
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    data_type = infer_data_type(series)
    if data_type == NUMERICAL:
        numbers = to_numeric(series).dropna().astype(float)
        if numbers.empty:
            raise ValueError(f"字段“{column}”没有有效数值。")
        stats = _numerical_stats(numbers)
        if numbers.nunique() <= CATEGORICAL_DISTINCT_LIMIT:
            stats.update(_categorical_stats(numbers))
        return stats
    return _categorical_stats(normalize_values(series).dropna())


def frequency_distribution(df, column, method="equal_width", bins=5):
    """Frequency distribution table for a numerical column.

    method: 'equal_width' (pd.cut) or 'equal_frequency' (pd.qcut).
    """
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效。")
    if bins < 1:
        raise ValueError("分箱数量必须大于 0。")
    numbers = get_numeric_series(df, column).dropna()
    if numbers.empty:
        raise ValueError(f"字段“{column}”没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(numbers, bins=bins)
    else:
        categories = pd.qcut(numbers, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    freq = counts.values.astype(int)
    total = int(freq.sum())
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": freq,
        "频率": (freq / total) if total else freq * 0.0,
        "累计频数": freq.cumsum(),
    })


def correlation(df, col_a, col_b, method="pearson"):
    """Correlation coefficient between two numerical fields (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    pair = pd.DataFrame({
        "a": get_numeric_series(df, col_a),
        "b": get_numeric_series(df, col_b),
    }).dropna()
    if len(pair) < 3:
        raise ValueError("有效成对样本不足 3 条，无法计算相关系数。")
    return float(pair["a"].corr(pair["b"], method=method))
