"""Statistical analysis: field classification, descriptive statistics,
outlier detection, Z-score normalization, frequency distribution and correlation."""

import re

import numpy as np
import pandas as pd

CATEGORY_THRESHOLD = 10
_DATE_PATTERN = re.compile(r"^\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def _check_numeric(df, column):
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段")


def _to_builtin(value):
    """Convert numpy scalars to plain Python scalars."""
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, AttributeError):
            return value
    return value


def is_date_like(series):
    """Return True when a text column mostly contains ISO-like dates (YYYY-MM-DD, YYYY/MM/DD, YYYY.MM.DD)."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        return False
    values = series.dropna()
    if values.empty:
        return False
    sample = values.astype(str).head(200)
    ratio = sample.map(lambda s: bool(_DATE_PATTERN.match(s))).mean()
    return bool(ratio >= 0.8)


def classify_field(series):
    """Classify a field.

    Returns one of:
      "numerical"   - numeric field with more than 10 distinct values
      "categorical" - numeric field with 10 or fewer distinct values (or boolean)
      "date"        - date field
      "text"        - text field (never treated as categorical)
    """
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        if series.nunique(dropna=True) > CATEGORY_THRESHOLD:
            return "numerical"
        return "categorical"
    if is_date_like(series):
        return "date"
    return "text"


def is_numerical_field(series):
    return classify_field(series) == "numerical"


def numeric_columns(df):
    """Return names of numeric (non-boolean) columns."""
    return [
        c for c in df.columns
        if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
    ]


def iqr_bounds(series):
    """Return (lower, upper) outlier bounds using the 1.5 * IQR rule."""
    values = series.dropna().astype(float)
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` is an IQR outlier."""
    _check_numeric(df, column)
    lower, upper = iqr_bounds(df[column])
    mask = (df[column] < lower) | (df[column] > upper)
    return df.loc[mask].copy()


def zscore_normalize(df, column):
    """Return the Z-score (population standard deviation) of a numerical column as a Series."""
    _check_numeric(df, column)
    values = df[column].astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=df.index)
    return (values - mean) / std


def detect_outliers_zscore(df, column, threshold):
    """Return rows whose absolute Z-score exceeds `threshold`."""
    _check_numeric(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须大于0")
    z = zscore_normalize(df, column)
    return df.loc[z.abs() > threshold].copy()


def _numeric_view(series):
    """Return the non-missing values as floats if the column is numeric, else None."""
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series.dropna().astype(float)
    non_null = series.dropna()
    if non_null.empty:
        return None
    coerced = pd.to_numeric(non_null, errors="coerce")
    if coerced.notna().sum() == len(non_null):
        return coerced.astype(float)
    return None


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numeric values -> "mean", "median", "std", "range", "quartiles": {"25%", "75%"}
    Categorical values (non-numeric, or numeric with <=10 distinct values)
        -> "counts", "frequencies", "mode", "unique_count"
    """
    _check_column(df, column)
    series = df[column]
    kind = classify_field(series)
    numeric_values = _numeric_view(series)
    result = {}

    if numeric_values is not None:
        values = numeric_values
        if len(values) > 0:
            quartiles = values.quantile([0.25, 0.75])
            q25 = float(quartiles.iloc[0])
            q75 = float(quartiles.iloc[1])
            mean = float(values.mean())
            median = float(values.median())
            std = float(values.std())
            rng = float(values.max() - values.min())
        else:
            q25 = q75 = mean = median = std = rng = float("nan")
        result.update({
            "mean": mean,
            "median": median,
            "std": std,
            "range": rng,
            "quartiles": {"25%": q25, "75%": q75},
        })

    if numeric_values is None or kind != "numerical":
        values = series.dropna()
        counts = values.value_counts()
        total = int(counts.sum())
        counts_dict = {_to_builtin(k): int(v) for k, v in counts.items()}
        frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
        mode = _to_builtin(counts.index[0]) if len(counts) else None
        result.update({
            "counts": counts_dict,
            "frequencies": frequencies,
            "mode": mode,
            "unique_count": int(values.nunique()),
        })
    return result


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table for a numerical column.

    method: "width" (equal-width bins) or "frequency" (equal-frequency bins).
    """
    _check_numeric(df, column)
    if bins < 2:
        raise ValueError("分箱数量必须不小于2")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式只能是 width（等宽）或 frequency（等频）")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = table["频数"] / total if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df, method="pearson", columns=None):
    """Correlation matrix between numerical fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能是 pearson 或 spearman")
    if columns is None:
        cols = numeric_columns(df)
    else:
        cols = list(columns)
        for c in cols:
            _check_numeric(df, c)
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数")
    return df[cols].astype(float).corr(method=method)
