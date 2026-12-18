"""Outlier detection, Z-score normalization, descriptive statistics, distribution and correlation."""
from typing import Dict, Tuple

import numpy as np
import pandas as pd

from data_processor import numeric_values

BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _try_numeric(df: pd.DataFrame, column: str):
    try:
        return numeric_values(df, column)
    except ValueError:
        return None


def iqr_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float]:
    """Return the IQR outlier boundaries (Q1 - 1.5*IQR, Q3 + 1.5*IQR)."""
    values = numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """Return the rows of df whose value falls outside the IQR boundaries."""
    lower, upper = iqr_bounds(df, column)
    values = numeric_values(df, column)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df.loc[mask.values].copy()


def zscore_normalize(df: pd.DataFrame, column: str) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """Add a Z-score column '<column>_zscore'. Returns the new DataFrame and the mean/std used."""
    values = numeric_values(df, column)
    mean = float(values.mean())
    std = float(values.std(ddof=1))
    if np.isnan(std) or std == 0:
        raise ValueError("标准差为0或样本不足，无法进行Z-score标准化。")
    result = df.copy()
    result[f"{column}_zscore"] = ((values - mean) / std).values
    return result, {"mean": mean, "std": std}


def get_descriptive_stats(df, column) -> dict:
    """Numeric: mean/median/std/range/quartiles. Categorical: counts/frequencies/mode/unique_count."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    numeric = None if pd.api.types.is_bool_dtype(series) else _try_numeric(df, column)
    if numeric is not None:
        values = numeric.dropna()
        if values.empty:
            raise ValueError("该字段没有有效数值。")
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

    texts = series.dropna().astype(str)
    counts = texts.value_counts()
    total = int(counts.sum())
    count_dict = {str(k): int(v) for k, v in counts.items()}
    frequency_dict = {str(k): (float(v) / total if total else 0.0) for k, v in counts.items()}
    mode = str(counts.index[0]) if not counts.empty else ""
    return {
        "counts": count_dict,
        "frequencies": frequency_dict,
        "mode": mode,
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, method="equal_width", bins=10) -> pd.DataFrame:
    """Frequency table with equal-width or equal-frequency binning."""
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if bins < 2:
        raise ValueError("分箱数量至少为 2。")
    values = numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
            "累计频数": cumulative,
        })
    return pd.DataFrame(rows, columns=["区间", "频数", "频率", "累计频数"])


def correlation_matrix(df, columns, method="pearson") -> pd.DataFrame:
    """Correlation coefficient matrix among numeric fields."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要两个数值字段。")
    data = pd.DataFrame({str(c): numeric_values(df, c).values for c in columns})
    return data.corr(method=method)
