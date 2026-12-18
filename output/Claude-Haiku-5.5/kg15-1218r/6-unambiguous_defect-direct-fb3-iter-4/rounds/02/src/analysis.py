"""统计分析与异常检测模块：描述性统计、IQR/Z-score异常检测、频数分布与相关系数。"""

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")


def require_columns(df: pd.DataFrame, columns: Sequence[str]) -> None:
    """检查字段是否存在，不存在则抛出中文提示的 ValueError。"""
    if not isinstance(df, pd.DataFrame):
        raise ValueError("数据必须为 pandas.DataFrame 类型")
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(str(m) for m in missing)}")


def require_column(df: pd.DataFrame, column: str) -> None:
    require_columns(df, [column])


def to_numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """将字段转换为浮点数序列（无法转换的值为 NaN），保留原索引。"""
    require_column(df, column)
    return pd.to_numeric(df[column], errors="coerce").astype(float)


def iqr_bounds(series: pd.Series) -> Tuple[float, float, float, float]:
    """计算 IQR 的 (Q1, Q3, 下界, 上界)，下界 = Q1 - 1.5*IQR，上界 = Q3 + 1.5*IQR。"""
    clean = series.dropna()
    if clean.empty:
        raise ValueError("该字段没有有效数值，无法计算四分位距")
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def iqr_outlier_mask(df: pd.DataFrame, column: str) -> pd.Series:
    """IQR 异常值布尔掩码（索引与 df 一致）。"""
    s = to_numeric_series(df, column)
    _, _, lower, upper = iqr_bounds(s)
    mask = (s < lower) | (s > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段中的异常值，返回异常值所在的行。"""
    mask = iqr_outlier_mask(df, column)
    return df[mask].copy()


def zscore_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score 标准化：(x - 均值) / 样本标准差（ddof=1），保留原索引。"""
    s = to_numeric_series(df, column)
    clean = s.dropna()
    if clean.size < 2:
        raise ValueError("有效数据量不足，无法计算 Z-score（至少需要2个有效值）")
    mean = clean.mean()
    std = clean.std(ddof=1)
    if std == 0 or np.isnan(std):
        return pd.Series(np.where(s.isna(), np.nan, 0.0), index=s.index)
    return (s - mean) / std


def zscore_outlier_mask(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.Series:
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于0")
    z = zscore_series(df, column)
    return (z.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """使用 Z-score（|z| > threshold）识别异常值，返回异常值所在的行。"""
    mask = zscore_outlier_mask(df, column, threshold)
    return df[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段返回：mean, median, std（样本标准差）, range, quartiles（{"25%", "75%"}）。
    分类字段返回：counts（{值: 频数}）, frequencies（{值: 频率比率}）,
    mode（唯一众数时为该值；存在并列众数时为列表）, unique_count（唯一值个数，不含缺失值）。
    """
    require_column(df, column)
    s = df[column]
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        clean = s.dropna().astype(float)
        if clean.empty:
            raise ValueError("该字段没有有效数值，无法计算描述性统计")
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std(ddof=1)) if len(clean) > 1 else 0.0,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }

    clean = s.dropna()
    value_counts = clean.value_counts(dropna=True)
    total = int(value_counts.sum())
    counts = {k: int(v) for k, v in value_counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    if value_counts.empty:
        mode: Any = []
    else:
        max_count = value_counts.max()
        modes = [k for k, v in value_counts.items() if v == max_count]
        mode = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(clean.nunique(dropna=True)),
    }


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """数值字段频数分布表。method: width（等宽分箱）或 frequency（等频分箱）。"""
    if bins < 1:
        raise ValueError("分箱数量必须大于等于1")
    s = to_numeric_series(df, column).dropna()
    if s.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布")
    if method == "width":
        cats = pd.cut(s, bins=bins, include_lowest=True)
    elif method == "frequency":
        cats = pd.qcut(s, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）")

    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率"] = result["频数"] / total if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    result["累计频率"] = result["累计频数"] / total if total else 0.0
    return result


def correlation_matrix(df: pd.DataFrame, columns: Optional[Sequence[str]] = None, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman")
    if columns is None:
        columns = [
            c for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
        ]
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段")
    require_columns(df, columns)
    data = pd.DataFrame({c: to_numeric_series(df, c) for c in columns})
    return data.corr(method=method)
