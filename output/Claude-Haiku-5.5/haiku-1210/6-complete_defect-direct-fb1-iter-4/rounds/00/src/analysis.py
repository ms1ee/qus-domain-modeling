"""Statistical analysis: metadata, missing values, IQR outliers, descriptive
statistics, frequency distributions and correlation coefficients."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")
FREQUENCY_METHODS = ("width", "frequency")
DATE_PARSE_THRESHOLD = 0.8
FIELD_TYPE_LABELS = {
    "numerical": "数值型",
    "categorical": "分类型",
    "date": "日期型",
}


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在")


def _to_py(value):
    """Convert numpy scalars to native Python objects."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def is_numeric_series(series):
    """Return True if the series is a numeric (non-boolean) dtype."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def detect_field_type(series):
    """Classify a series as 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if is_numeric_series(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    values = series.dropna()
    if values.empty:
        return "categorical"
    sample = values.head(200)
    try:
        numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    except (TypeError, ValueError):
        numeric_ratio = 0.0
    if numeric_ratio >= DATE_PARSE_THRESHOLD:
        # Numeric-looking text is treated as categorical, not as a date.
        return "categorical"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample.astype(str), errors="coerce")
        if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
            return "date"
    except (ValueError, TypeError, OverflowError):
        pass
    return "categorical"


def field_metadata(df):
    """Return a DataFrame describing each field: name, type, missing count/ratio, unique count."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": FIELD_TYPE_LABELS[detect_field_type(series)],
            "缺失数": missing,
            "缺失比例": f"{ratio:.2%}",
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例", "唯一值数"])


def missing_summary(df):
    """Return (field_level_df, record_level_dict) describing missing values."""
    total = len(df)
    missing_counts = [int(df[c].isna().sum()) for c in df.columns]
    fields = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": missing_counts,
    })
    if total:
        fields["缺失比例"] = [count / total for count in missing_counts]
    else:
        fields["缺失比例"] = [0.0 for _ in missing_counts]
    row_missing = df.isna().any(axis=1) if df.shape[1] else pd.Series([], dtype=bool)
    records = {
        "总记录数": total,
        "含缺失值记录数": int(row_missing.sum()),
        "完整记录数": int((~row_missing).sum()),
        "含缺失值记录比例": float(row_missing.mean()) if total else 0.0,
    }
    return fields, records


def iqr_bounds(series):
    """Return (lower_bound, upper_bound, q1, q3) computed with the IQR rule."""
    data = pd.to_numeric(series, errors="coerce").dropna()
    if data.empty:
        raise ValueError("字段没有有效数值，无法计算 IQR")
    q1 = float(data.quantile(0.25))
    q3 = float(data.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    _check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段，无法进行 IQR 异常值检测")
    lower, upper, _, _ = iqr_bounds(df[column])
    series = df[column]
    mask = (series < lower) | (series > upper)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical/date column -> keys: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        data = series.dropna().astype(float)
        if data.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值")
        quartiles = data.quantile([0.25, 0.75])
        std = float(data.std()) if len(data) > 1 else 0.0
        if np.isnan(std):
            std = 0.0
        return {
            "mean": float(data.mean()),
            "median": float(data.median()),
            "std": std,
            "range": float(data.max() - data.min()),
            "quartiles": {
                "25%": float(quartiles.loc[0.25]),
                "75%": float(quartiles.loc[0.75]),
            },
        }

    data = series.dropna()
    counts_series = data.value_counts()
    total = int(counts_series.sum())
    counts = {_to_py(k): int(v) for k, v in counts_series.items()}
    frequencies = {}
    if total:
        frequencies = {_to_py(k): float(v) / total for k, v in counts_series.items()}
    mode = _to_py(counts_series.index[0]) if not counts_series.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(counts_series.size),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table for a numerical column.

    method: 'width' (equal-width bins) or 'frequency' (equal-frequency bins).
    """
    _check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段")
    if method not in FREQUENCY_METHODS:
        raise ValueError("分箱方法无效")
    data = df[column].dropna().astype(float)
    if data.empty:
        raise ValueError("字段没有有效数值，无法生成频数分布")
    if method == "width":
        categories = pd.cut(data, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(data, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    values = counts.values.astype(int)
    return pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": values,
        "频率": np.round(values / total, 4),
        "累计频数": np.cumsum(values),
    })


def correlation_matrix(df, method="pearson"):
    """Correlation coefficient matrix among numerical fields (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，仅支持 pearson 或 spearman")
    numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数")
    return numeric.corr(method=method).round(4)
