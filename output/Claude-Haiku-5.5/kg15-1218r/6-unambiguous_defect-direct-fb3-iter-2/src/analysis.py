"""统计分析：描述统计、频数分布、相关系数、IQR 与 Z-score 异常值检测。"""

from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

IQR_MULTIPLIER = 1.5


def numeric_series(series: pd.Series) -> Optional[pd.Series]:
    """若字段可视为数值型则返回数值序列（非数值字符串会被转换），否则返回 None。"""
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series
    if pd.api.types.is_datetime64_any_dtype(series):
        return None
    non_null = series.dropna()
    if non_null.empty:
        return None
    converted = pd.to_numeric(non_null, errors="coerce")
    if converted.notna().all():
        return pd.to_numeric(series, errors="coerce")
    return None


def _require_numeric(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    num = numeric_series(df[column])
    if num is None:
        raise ValueError(f"字段 {column} 不是数值型字段")
    return num


def iqr_bounds(num: pd.Series) -> Tuple[float, float]:
    """计算 IQR 方法的下界与上界（Q1 - 1.5*IQR, Q3 + 1.5*IQR）。"""
    q1 = num.quantile(0.25)
    q3 = num.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - IQR_MULTIPLIER * iqr), float(q3 + IQR_MULTIPLIER * iqr)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段中的异常值，返回异常记录所在的行。"""
    num = _require_numeric(df, column)
    lower, upper = iqr_bounds(num)
    mask = ((num < lower) | (num > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def zscore_values(num: pd.Series) -> pd.Series:
    """Z-score 标准化：(x - 均值) / 样本标准差。标准差为 0 时返回全 0。"""
    mean = num.mean()
    std = num.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=num.index)
    return (num - mean) / std


def zscore_outlier_mask(num: pd.Series, threshold: float = 3.0) -> pd.Series:
    """Z-score 异常标记：|z| > threshold 的记录为 True。"""
    return zscore_values(num).abs() > threshold


def _plain(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    return value


def _categorical_stats(series: pd.Series) -> Dict[str, Any]:
    clean = series.dropna()
    if isinstance(clean.dtype, pd.CategoricalDtype):
        clean = clean.astype(object)
    total = int(clean.size)
    counts_series = clean.value_counts(dropna=True)
    # 去除分类类型中未出现的类别（计数为 0）
    counts_series = counts_series[counts_series > 0]
    counts = {_plain(k): int(v) for k, v in counts_series.items()}
    frequencies = {_plain(k): (float(v) / total if total else 0.0)
                   for k, v in counts_series.items()}
    if counts_series.empty:
        mode: Any = None
    else:
        top = counts_series.max()
        modes = sorted((_plain(k) for k, v in counts_series.items() if v == top), key=str)
        # 唯一众数返回单个值；存在并列众数时返回列表
        mode = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts_series)),
    }


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述统计。
    数值字段（数值类型dtype）返回：mean, median, std(样本标准差), range(极差), quartiles({"25%", "75%"})。
    分类字段返回：counts, frequencies(占比), mode(唯一众数为单个值，并列时为列表), unique_count。
    文本型（object）字段一律按分类字段统计，即使其取值看起来像数字。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    is_numeric_dtype = (pd.api.types.is_numeric_dtype(series)
                        and not pd.api.types.is_bool_dtype(series))
    if not is_numeric_dtype:
        return _categorical_stats(series)
    clean = series.dropna().astype(float)
    if clean.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    std = float(clean.std(ddof=1)) if len(clean) > 1 else 0.0
    return {
        "mean": float(clean.mean()),
        "median": float(clean.median()),
        "std": std,
        "range": float(clean.max() - clean.min()),
        "quartiles": {
            "25%": float(clean.quantile(0.25)),
            "75%": float(clean.quantile(0.75)),
        },
    }


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """数值字段频数分布表。method: 'width' 等宽分箱，'frequency' 等频分箱。"""
    num = _require_numeric(df, column).dropna()
    if num.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分组数必须为正整数")
    if method == "width":
        cats = pd.cut(num, bins=bins)
    elif method == "frequency":
        cats = pd.qcut(num, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法只能是 width（等宽）或 frequency（等频）")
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


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """数值字段之间的相关系数矩阵，method 可为 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能是 pearson 或 spearman")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段")
    frame = pd.DataFrame({c: _require_numeric(df, c) for c in columns})
    return frame.corr(method=method)
