"""Statistical analysis helpers: type inference, descriptive statistics, IQR outliers,
frequency distributions and correlation coefficients."""
from __future__ import annotations

import warnings
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"

TYPE_LABELS = {NUMERICAL: "数值型", CATEGORICAL: "分类型", DATE: "日期型"}


def ensure_column(df: pd.DataFrame, column: str) -> None:
    """Raise a descriptive error when the DataFrame or column is invalid."""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("数据必须为 pandas.DataFrame 类型")
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def infer_column_type(series: pd.Series) -> str:
    """Infer whether a column is numerical, date or categorical."""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    if pd.to_numeric(non_null, errors="coerce").notna().all():
        return NUMERICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return CATEGORICAL
    if parsed.notna().all():
        return DATE
    return CATEGORICAL


def column_types(df: pd.DataFrame) -> Dict[str, str]:
    """Return the inferred type of every column."""
    return {str(col): infer_column_type(df[col]) for col in df.columns}


def require_numerical(series: pd.Series, column: str) -> None:
    """Raise ValueError when the column cannot be treated as numerical."""
    if infer_column_type(series) != NUMERICAL:
        raise ValueError(f"字段 '{column}' 不是数值型字段")


def to_numeric_series(series: pd.Series) -> pd.Series:
    """Convert a series to float, turning invalid entries into NaN."""
    return pd.to_numeric(series, errors="coerce").astype(float)


def iqr_bounds(values: pd.Series) -> Tuple[float, float]:
    """Return the (lower, upper) IQR fences of the given numeric values."""
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def outlier_mask_iqr(df: pd.DataFrame, column: str) -> pd.Series:
    """Boolean mask marking outliers according to the IQR rule."""
    ensure_column(df, column)
    require_numerical(df[column], column)
    values = to_numeric_series(df[column])
    valid = values.dropna()
    if valid.empty:
        return pd.Series(False, index=df.index)
    lower, upper = iqr_bounds(valid)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = outlier_mask_iqr(df, column)
    return df.loc[mask].copy()


def _py(value: Any) -> Any:
    """Convert numpy scalars to native Python values."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def _categorical_stats(series: pd.Series) -> Dict[str, Any]:
    values = series.dropna()
    counts_series = values.value_counts(sort=True)
    total = int(counts_series.sum())
    counts = {_py(k): int(v) for k, v in counts_series.items()}
    frequencies = {_py(k): (int(v) / total if total else 0.0) for k, v in counts_series.items()}
    mode = _py(counts_series.index[0]) if len(counts_series) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column -> keys: counts, frequencies, mode, unique_count.
    Date column -> categorical keys plus min and max (as YYYY-MM-DD strings).
    """
    ensure_column(df, column)
    series = df[column]
    col_type = infer_column_type(series)

    if col_type == NUMERICAL:
        values = to_numeric_series(series).dropna()
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值")
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    if col_type == DATE:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(series, errors="coerce")
        valid = parsed.dropna()
        texts = valid.dt.strftime("%Y-%m-%d")
        stats = _categorical_stats(texts)
        if not valid.empty:
            stats["min"] = valid.min().strftime("%Y-%m-%d")
            stats["max"] = valid.max().strftime("%Y-%m-%d")
        else:
            stats["min"] = None
            stats["max"] = None
        return stats

    return _categorical_stats(series)


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """Frequency distribution table for a numerical column.

    method: "width" -> equal-width bins, "frequency" -> equal-frequency bins.
    """
    ensure_column(df, column)
    require_numerical(df[column], column)
    if method not in ("width", "frequency"):
        raise ValueError("分箱方式必须为 width（等宽）或 frequency（等频）")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数")
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值")

    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total if total else 0.0,
    })
    result["累计频数"] = result["频数"].cumsum()
    result["累计频率"] = result["频率"].cumsum()
    return result


def correlation_matrix(df: pd.DataFrame, columns: Optional[Sequence[str]] = None,
                       method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix (pearson or spearman) of numerical columns."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman")
    if columns is None:
        columns = [c for c in df.columns if infer_column_type(df[c]) == NUMERICAL]
    else:
        for col in columns:
            ensure_column(df, col)
            require_numerical(df[col], col)
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数")
    numeric = pd.DataFrame({str(c): to_numeric_series(df[c]) for c in columns})
    return numeric.corr(method=method)
