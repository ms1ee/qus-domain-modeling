"""统计分析模块：IQR 异常值检测、描述性统计、频数分布与相关系数。"""

import pandas as pd

from utils import is_numeric_column, require_column

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "freq")


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    require_column(df, column)
    series = df[column]
    if not is_numeric_column(series):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    return series


def iqr_bounds(series: pd.Series) -> tuple[float, float]:
    """返回 IQR 方法的下界与上界。"""
    clean = series.dropna()
    q1 = clean.quantile(0.25)
    q3 = clean.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def iqr_outlier_mask(series: pd.Series) -> pd.Series:
    """返回 IQR 异常值的布尔掩码。"""
    lower, upper = iqr_bounds(series)
    return (series < lower) | (series > upper)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法检测数值字段异常值，返回异常记录行。"""
    series = _numeric_series(df, column)
    return df[iqr_outlier_mask(series)].copy()


def zscore_series(series: pd.Series) -> pd.Series:
    """计算 Z-score 值；标准差为 0 或无效时返回全 0。"""
    std = series.std()
    mean = series.mean()
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=series.index)
    return (series - mean) / std


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """计算字段描述性统计。

    数值型返回键：mean, median, std, range, quartiles（含 "25%" 与 "75%"）
    分类型返回键：counts, frequencies, mode, unique_count
    """
    require_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        clean = series.dropna().astype(float)
        if clean.empty:
            raise ValueError(f"字段 {column} 没有有效数值。")
        q1 = clean.quantile(0.25)
        q3 = clean.quantile(0.75)
        std = float(clean.std()) if len(clean) > 1 else 0.0
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": std,
            "range": float(clean.max() - clean.min()),
            "quartiles": {"25%": float(q1), "75%": float(q3)},
        }

    clean = series.dropna()
    if clean.empty:
        raise ValueError(f"字段 {column} 没有有效取值。")
    counts_series = clean.value_counts()
    total = int(counts_series.sum())
    counts = {str(k): int(v) for k, v in counts_series.items()}
    frequencies = {str(k): float(v) / total for k, v in counts_series.items()}
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": str(counts_series.index[0]),
        "unique_count": int(len(counts_series)),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "width", bins: int = 10) -> pd.DataFrame:
    """生成数值字段频数分布表。

    method: "width" 等宽分箱；"freq" 等频分箱。
    """
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效。")
    if bins < 2:
        raise ValueError("分箱数至少为 2。")
    series = _numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    if method == "width":
        categories = pd.cut(series, bins=bins)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = (table["频数"] / total).round(4)
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df: pd.DataFrame, columns: list[str],
                       method: str = "pearson") -> pd.DataFrame:
    """计算多个数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，请选择 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    for col in columns:
        _numeric_series(df, col)
    return df[list(columns)].corr(method=method).round(4)
