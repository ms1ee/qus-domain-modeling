"""Statistical analysis utilities.

Provides data typing, field metadata, descriptive statistics, IQR outlier
detection, frequency distribution and correlation analysis.
"""

import warnings

import pandas as pd

CATEGORICAL_MAX_DISTINCT = 10
DATE_PARSE_RATIO = 0.9

TYPE_NUMERICAL = "numerical"
TYPE_TEXT = "text"
TYPE_DATE = "date"


def determine_data_type(series):
    """Return 'numerical', 'date' or 'text' for a pandas Series."""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_TEXT
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_TEXT
    sample = non_null.head(500)
    try:
        pd.to_numeric(sample)
        return TYPE_NUMERICAL
    except (ValueError, TypeError):
        pass
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample.astype(str), errors="coerce")
    except (ValueError, TypeError, OverflowError):
        return TYPE_TEXT
    if parsed.notna().mean() >= DATE_PARSE_RATIO:
        return TYPE_DATE
    return TYPE_TEXT


def to_numeric_series(series):
    """Convert a Series to float values, raising ValueError if impossible."""
    if pd.api.types.is_bool_dtype(series):
        raise ValueError("布尔型字段不能进行数值计算。")
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    converted = pd.to_numeric(series, errors="coerce")
    if converted.isna().sum() > series.isna().sum():
        raise ValueError("字段中包含无法转换为数值的内容。")
    return converted.astype(float)


def numeric_columns(df):
    """Return the names of columns whose data type is numerical."""
    return [c for c in df.columns if determine_data_type(df[c]) == TYPE_NUMERICAL]


def get_field_metadata(df):
    """Return metadata for every field: name, dataType, isCategorical,
    distinctValueCount and missingProportion."""
    total = len(df)
    result = []
    for col in df.columns:
        series = df[col]
        data_type = determine_data_type(series)
        distinct = int(series.nunique(dropna=True))
        categorical = data_type == TYPE_NUMERICAL and distinct <= CATEGORICAL_MAX_DISTINCT
        missing = float(series.isna().sum()) / total if total else 0.0
        result.append({
            "name": str(col),
            "dataType": data_type,
            "isCategorical": bool(categorical),
            "distinctValueCount": distinct,
            "missingProportion": missing,
        })
    return result


def _to_python_scalar(value):
    """Convert NumPy scalars to native Python scalars."""
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, AttributeError):
            return value
    return value


def _is_true_numeric_dtype(series):
    """True only for real numeric dtypes (not bool, not numeric-looking text)."""
    return (pd.api.types.is_numeric_dtype(series)
            and not pd.api.types.is_bool_dtype(series))


def get_descriptive_stats(df, column):
    """Descriptive statistics for one field.

    Numerical column (real numeric dtype):
        {"mean", "median", "std", "range", "quartiles": {"25%", "75%"}}
    Categorical column (any other column, including numeric-looking text):
        {"counts", "frequencies", "mode", "unique_count"}
        counts/frequencies are keyed by the original field values.
    """
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    series = df[column]

    if _is_true_numeric_dtype(series):
        num = to_numeric_series(series).dropna()
        if num.empty:
            raise ValueError("该字段没有有效的数值。")
        std = float(num.std(ddof=1)) if len(num) > 1 else 0.0
        return {
            "mean": float(num.mean()),
            "median": float(num.median()),
            "std": std,
            "range": float(num.max() - num.min()),
            "quartiles": {
                "25%": float(num.quantile(0.25)),
                "75%": float(num.quantile(0.75)),
            },
        }

    distinct = int(series.nunique(dropna=True))
    non_null = series.dropna()
    total = len(non_null)
    value_counts = non_null.value_counts()
    counts = {}
    for k, v in value_counts.items():
        counts[_to_python_scalar(k)] = int(v)
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    if total:
        mode_values = non_null.mode()
        mode = str(_to_python_scalar(mode_values.iloc[0]))
    else:
        mode = ""
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": distinct,
    }


def iqr_bounds(series):
    """Return (lower_bound, upper_bound) using the 1.5 * IQR rule."""
    num = to_numeric_series(series).dropna()
    if num.empty:
        raise ValueError("该字段没有有效的数值。")
    q1 = float(num.quantile(0.25))
    q3 = float(num.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    lower, upper = iqr_bounds(df[column])
    num = to_numeric_series(df[column])
    mask = (num < lower) | (num > upper)
    return df.loc[mask].copy()


def frequency_distribution(df, column, method="equal_width", bins=10):
    """Frequency table of a numerical field.

    method: 'equal_width' or 'equal_frequency'.
    Returns DataFrame with lower_bound, upper_bound, count, frequency_rate.
    """
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    if method not in ("equal_width", "equal_frequency"):
        raise ValueError("分箱方式仅支持 equal_width 或 equal_frequency。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    num = to_numeric_series(df[column]).dropna()
    if num.empty:
        raise ValueError("该字段没有有效的数值。")
    if method == "equal_width":
        categories = pd.cut(num, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(num, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = len(num)
    rows = []
    for interval, count in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "count": int(count),
            "frequency_rate": float(count) / total,
        })
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "count", "frequency_rate"])


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix among numerical columns.

    method: 'pearson' or 'spearman'.
    """
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    data = {}
    for col in columns:
        if col not in df.columns:
            raise ValueError(f"字段 '{col}' 不存在。")
        data[col] = to_numeric_series(df[col])
    return pd.DataFrame(data).corr(method=method)
