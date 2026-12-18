"""Data content cleaning: missing values and outliers."""
import pandas as pd
from pandas.api import types as ptypes

from src.analysis import compute_iqr_bounds, ensure_numeric, zscore_series


def _check_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def get_missing_statistics(df: pd.DataFrame):
    """Return (field-dimension stats, record-dimension stats)."""
    total_rows = len(df)
    missing_counts = df.isna().sum()
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": missing_counts.values.astype(int),
    })
    field_stats["缺失比例"] = field_stats["缺失数量"] / total_rows if total_rows else 0.0

    per_row = df.isna().sum(axis=1)
    counts = per_row.value_counts().sort_index()
    record_stats = pd.DataFrame({
        "缺失字段数": counts.index.astype(int),
        "记录数": counts.values.astype(int),
    })
    record_stats["占比"] = record_stats["记录数"] / total_rows if total_rows else 0.0
    return field_stats, record_stats


def drop_missing_rows(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    """Drop records containing missing values in the given columns (all columns if None)."""
    return df.dropna(subset=columns).reset_index(drop=True)


def drop_missing_columns(df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Drop columns whose missing ratio is greater than threshold (0-1)."""
    if not 0 <= threshold <= 1:
        raise ValueError("缺失比例阈值必须在 0 到 1 之间")
    ratio = df.isna().mean()
    keep = [c for c in df.columns if ratio[c] <= threshold]
    return df[keep].copy()


def handle_missing_values_fill(df: pd.DataFrame, column, method: str) -> pd.DataFrame:
    """Fill missing values of one column.
    method: 'mean', 'median', 'mode', or 'custom:<value>'."""
    _check_column(df, column)
    raw_method = str(method).strip()
    key = raw_method.lower()
    result = df.copy()
    series = result[column]

    if key in ("mean", "median"):
        numeric = ensure_numeric(df, column)
        value = numeric.mean() if key == "mean" else numeric.median()
        if pd.isna(value):
            raise ValueError("该字段没有可用的数值，无法计算统计量")
        result[column] = numeric.fillna(value)
    elif key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数")
        result[column] = series.fillna(modes.iloc[0])
    elif key.startswith("custom:"):
        text = raw_method.split(":", 1)[1]
        if text == "":
            raise ValueError("自定义填充值不能为空")
        value = text
        if ptypes.is_numeric_dtype(series):
            try:
                value = float(text)
            except ValueError as exc:
                raise ValueError("数值字段的自定义填充值必须是数字") from exc
        result[column] = series.fillna(value)
    else:
        raise ValueError(f"不支持的填充方式：{method}")
    return result


def handle_iqr_outliers(df: pd.DataFrame, column, mode: str = "mark") -> pd.DataFrame:
    """Handle IQR outliers. mode: 'mark' (add flag column), 'cap' (clip to bounds), 'nan' (set to empty)."""
    _check_column(df, column)
    numeric = ensure_numeric(df, column)
    _, _, lower, upper = compute_iqr_bounds(numeric)
    is_outlier = ((numeric < lower) | (numeric > upper)).fillna(False).to_numpy(dtype=bool)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_is_outlier"] = is_outlier
    elif mode == "cap":
        result[column] = numeric.clip(lower, upper)
    elif mode == "nan":
        result[column] = numeric.mask(is_outlier)
    else:
        raise ValueError("异常值处理方式无效")
    return result


def zscore_normalize(df: pd.DataFrame, column, threshold: float) -> pd.DataFrame:
    """Add Z-score column and a flag column marking |z| > threshold."""
    _check_column(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0")
    numeric = ensure_numeric(df, column)
    z = zscore_series(numeric)
    result = df.copy()
    result[f"{column}_zscore"] = z.round(6).to_numpy()
    result[f"{column}_z_outlier"] = (z.abs() > threshold).to_numpy(dtype=bool)
    return result
