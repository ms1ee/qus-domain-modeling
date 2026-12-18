"""Content cleaning: missing values and outliers."""

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

FILL_METHODS = ("mean", "median", "mode")
OUTLIER_STRATEGIES = ("mark", "median", "clip", "missing")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _check_numeric(df, column):
    _check_column(df, column)
    series = df[column]
    if not ptypes.is_numeric_dtype(series) or ptypes.is_bool_dtype(series):
        raise ValueError(f"字段“{column}”不是数值字段。")


def missing_value_stats(df):
    """Return (field_stats_df, record_stats_dict) describing missing values."""
    total = len(df)
    field_stats = pd.DataFrame({
        "field": [str(c) for c in df.columns],
        "missing_count": [int(df[c].isna().sum()) for c in df.columns],
    })
    field_stats["missing_ratio"] = field_stats["missing_count"].map(
        lambda n: round(n / total, 4) if total else 0.0
    )
    per_row = df.isna().sum(axis=1)
    rows_with_missing = int((per_row > 0).sum())
    record_stats = {
        "total_rows": total,
        "rows_with_missing": rows_with_missing,
        "complete_rows": total - rows_with_missing,
        "record_missing_ratio": round(rows_with_missing / total, 4) if total else 0.0,
    }
    return field_stats, record_stats


def _coerce_custom(raw, series):
    if ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series):
        try:
            return float(raw)
        except ValueError as exc:
            raise ValueError("自定义填充值必须与数值字段类型匹配。") from exc
    return raw


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: 'mean', 'median', 'mode', or 'custom:<value>'.
    Returns the filled DataFrame.
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    method_str = str(method).strip()
    key = method_str.lower()

    if key in ("mean", "median"):
        if not ptypes.is_numeric_dtype(series) or ptypes.is_bool_dtype(series):
            raise ValueError("均值/中位数填充仅适用于数值字段。")
        value = series.mean() if key == "mean" else series.median()
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("字段无有效值，无法计算众数。")
        value = modes.iloc[0]
    elif key.startswith("custom:"):
        raw = method_str[len("custom:"):]
        if raw == "":
            raise ValueError("自定义填充值不能为空。")
        value = _coerce_custom(raw, series)
    else:
        raise ValueError(f"不支持的填充方式：{method}（可选 mean、median、mode、custom:<值>）。")

    if not isinstance(value, str) and pd.isna(value):
        raise ValueError("字段无有效值，无法计算填充值。")
    result[column] = series.fillna(value)
    return result


def drop_missing_values(df, columns=None, how="any"):
    """Delete rows containing missing values in the given columns (all columns if None)."""
    if how not in ("any", "all"):
        raise ValueError("删除方式应为 any 或 all。")
    if columns is not None:
        for c in columns:
            _check_column(df, c)
    return df.dropna(subset=columns, how=how).reset_index(drop=True)


def iqr_bounds(series):
    """Return (lower_bound, upper_bound) using the IQR rule."""
    clean = series.dropna().astype(float)
    q1 = clean.quantile(0.25)
    q3 = clean.quantile(0.75)
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def iqr_outlier_mask(df, column):
    """Boolean Series marking outliers by the IQR algorithm (NaN treated as not outlier)."""
    _check_numeric(df, column)
    series = df[column].astype(float)
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return mask.fillna(False).astype(bool)


def _zscores(series):
    values = series.astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        return values * 0.0
    return (values - mean) / std


def zscore_transform(df, column, new_column=None):
    """Add a Z-score normalised column (population standard deviation)."""
    _check_numeric(df, column)
    new_column = new_column or f"{column}_zscore"
    result = df.copy()
    result[new_column] = _zscores(df[column])
    return result


def zscore_outlier_mask(df, column, threshold=3.0):
    """Boolean Series marking values whose |z-score| exceeds threshold."""
    _check_numeric(df, column)
    if not isinstance(threshold, (int, float)) or threshold <= 0:
        raise ValueError("Z-score阈值必须为大于0的数值。")
    z = _zscores(df[column])
    return (z.abs() > threshold).fillna(False).astype(bool)


def handle_outliers(df, column, mask, strategy="mark", flag_column=None):
    """Handle outliers flagged by mask.

    strategy: 'mark' (add boolean flag column), 'median' (replace with median of normal values),
              'clip' (clip to IQR bounds), 'missing' (set to NaN).
    """
    _check_numeric(df, column)
    if strategy not in OUTLIER_STRATEGIES:
        raise ValueError("异常值处理方式无效，可选：" + "、".join(OUTLIER_STRATEGIES))
    mask = pd.Series(mask, index=df.index).fillna(False).astype(bool)
    result = df.copy()

    if strategy == "mark":
        name = flag_column or f"{column}_outlier"
        result[name] = mask
    elif strategy == "missing":
        result[column] = result[column].mask(mask, np.nan)
    elif strategy == "median":
        normal = result.loc[~mask, column].dropna()
        if normal.empty:
            raise ValueError("没有非异常值，无法计算中位数。")
        result[column] = result[column].mask(mask, normal.median())
    elif strategy == "clip":
        lower, upper = iqr_bounds(result[column])
        clipped = result[column].clip(lower, upper)
        result[column] = result[column].mask(mask, clipped)
    return result
