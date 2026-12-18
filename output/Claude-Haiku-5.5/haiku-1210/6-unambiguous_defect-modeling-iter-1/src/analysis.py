"""统计分析与异常检测模块：描述性统计、频数分布、相关系数、IQR 与 Z-score 异常检测。"""

from __future__ import annotations

import pandas as pd


def to_numeric_series(series: pd.Series):
    """若字段可视为数值型则返回 float 序列，否则返回 None。"""
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    if pd.api.types.is_datetime64_any_dtype(series):
        return None
    if series.dropna().empty:
        return None
    converted = pd.to_numeric(series, errors="coerce")
    if converted[series.notna()].isna().any():
        return None
    return converted.astype(float)


def _require_numeric(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    num = to_numeric_series(df[column])
    if num is None:
        raise ValueError(f"字段「{column}」不是数值型字段。")
    return num


def iqr_bounds(num: pd.Series) -> tuple:
    """返回 IQR 算法的下界与上界（Q1 - 1.5*IQR, Q3 + 1.5*IQR）。"""
    valid = num.dropna()
    if valid.empty:
        return float("nan"), float("nan")
    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def zscore_values(num: pd.Series) -> pd.Series:
    """计算 Z-score 标准化值（样本标准差）。常数序列返回 0。"""
    valid = num.dropna()
    mean = float(valid.mean()) if not valid.empty else 0.0
    std = float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
    if pd.isna(std) or std == 0:
        std = 1.0
    return (num - mean) / std


def outlier_bounds(num: pd.Series, method: str = "iqr", z_threshold: float = 3.0) -> tuple:
    """根据算法返回异常值判定的下界与上界。"""
    if method == "iqr":
        return iqr_bounds(num)
    if method == "zscore":
        valid = num.dropna()
        if valid.empty:
            return float("nan"), float("nan")
        mean = float(valid.mean())
        std = float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
        if pd.isna(std) or std == 0:
            return mean, mean
        return mean - z_threshold * std, mean + z_threshold * std
    raise ValueError(f"不支持的异常检测算法：{method}")


def outlier_mask(num: pd.Series, method: str = "iqr", z_threshold: float = 3.0) -> pd.Series:
    """返回布尔序列，True 表示异常值。"""
    lower, upper = outlier_bounds(num, method, z_threshold)
    return ((num < lower) | (num > upper)).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段中的异常值行，返回异常值所在的记录。"""
    num = _require_numeric(df, column)
    mask = outlier_mask(num, "iqr")
    return df.loc[mask.values].copy()


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.Series:
    """对数值字段执行 Z-score 标准化，返回标准化后的序列。"""
    num = _require_numeric(df, column)
    return zscore_values(num)


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """使用 Z-score 阈值识别异常值行（|z| > threshold）。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    num = _require_numeric(df, column)
    mask = outlier_mask(num, "zscore", threshold)
    return df.loc[mask.values].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """计算描述性统计。

    数值字段返回键：mean, median, std(样本标准差), range, quartiles({"25%", "75%"})。
    分类字段返回键：counts, frequencies（比例，0-1）, mode（众数列表）, unique_count。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    num = to_numeric_series(series)
    if num is not None:
        valid = num.dropna()
        if valid.empty:
            raise ValueError("字段没有有效数值，无法计算描述性统计。")
        std = float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
        return {
            "mean": float(valid.mean()),
            "median": float(valid.median()),
            "std": std,
            "range": float(valid.max() - valid.min()),
            "quartiles": {
                "25%": float(valid.quantile(0.25)),
                "75%": float(valid.quantile(0.75)),
            },
        }
    valid = series.dropna()
    counts = valid.value_counts()
    total = int(counts.sum())
    count_dict = {str(k): int(v) for k, v in counts.items()}
    freq_dict = {str(k): (int(v) / total if total else 0.0) for k, v in counts.items()}
    modes = [str(m) for m in valid.mode().tolist()]
    return {
        "counts": count_dict,
        "frequencies": freq_dict,
        "mode": modes,
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width",
                           bins: int = 10) -> pd.DataFrame:
    """生成数值字段频数分布表，method 为 equal_width（等宽）或 equal_frequency（等频）。"""
    num = _require_numeric(df, column)
    valid = num.dropna()
    if valid.empty:
        raise ValueError("字段没有有效数值，无法计算频数分布。")
    if method == "equal_width":
        cats = pd.cut(valid, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        cats = pd.qcut(valid, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = cats.value_counts(sort=False)
    total = int(len(valid))
    rows = []
    cumulative = 0.0
    for interval, count in counts.items():
        rate = int(count) / total
        cumulative += rate
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": rate,
            "累计频率": cumulative,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率", "累计频率"])


def correlation_coefficient(df: pd.DataFrame, column_a: str, column_b: str,
                            method: str = "pearson") -> float:
    """计算两个数值字段的相关系数（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    a = _require_numeric(df, column_a)
    b = _require_numeric(df, column_b)
    pair = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
    if len(pair) < 2:
        raise ValueError("有效成对样本不足 2 个，无法计算相关系数。")
    return float(pair["a"].corr(pair["b"], method=method))


def correlation_matrix(df: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    """计算所有数值字段之间的相关系数矩阵。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    data = {}
    for col in df.columns:
        num = to_numeric_series(df[col])
        if num is not None:
            data[col] = num
    if len(data) < 2:
        raise ValueError("数值字段少于 2 个，无法计算相关矩阵。")
    frame = pd.DataFrame(data)
    return frame.corr(method=method)
