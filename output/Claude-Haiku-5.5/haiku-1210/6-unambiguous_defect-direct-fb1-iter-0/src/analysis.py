"""统计分析与异常检测：描述性统计、频数分布、相关系数、IQR 与 Z-score 方法。"""
import pandas as pd

from utils import try_numeric


def numeric_series(df, column):
    """获取字段的数值序列，非数值字段抛出 ValueError。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = try_numeric(df[column])
    if series is None:
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return series


def get_iqr_bounds(series, k=1.5):
    """计算 IQR 边界 (Q1 - k*IQR, Q3 + k*IQR)。"""
    clean = pd.Series(series).dropna()
    q1 = clean.quantile(0.25)
    q3 = clean.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - k * iqr), float(q3 + k * iqr)


def zscore_series(series):
    """计算 Z-score：(x - 均值) / 样本标准差。标准差为 0 时返回 0。"""
    clean = series.dropna()
    mean = clean.mean()
    std = clean.std(ddof=1) if len(clean) > 1 else float("nan")
    if pd.isna(std) or std == 0:
        return pd.Series(
            [0.0 if pd.notna(v) else float("nan") for v in series], index=series.index)
    return (series - mean) / std


def outlier_bounds(series, method="iqr", threshold=3.0):
    """返回异常值判定边界 (lower, upper)。method 为 iqr 或 zscore。"""
    clean = series.dropna()
    if method == "iqr":
        return get_iqr_bounds(clean)
    if method == "zscore":
        mean = float(clean.mean())
        std = float(clean.std(ddof=1)) if len(clean) > 1 else 0.0
        return mean - threshold * std, mean + threshold * std
    raise ValueError(f"不支持的异常检测方法：{method}")


def detect_outliers_iqr(df, column):
    """IQR 算法检测数值字段异常值，返回异常值所在的行。"""
    series = numeric_series(df, column)
    lower, upper = get_iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def _to_native(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, AttributeError):
            return value
    return value


def get_descriptive_stats(df, column):
    """描述性统计。
    数值字段返回：mean, median, std(样本标准差), range(极差), quartiles({"25%","75%"})。
    分类字段返回：counts, frequencies(比率), mode(唯一众数为单个值，并列众数为列表), unique_count。
    分类字段的键保留原始取值（不转为字符串）。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    raw = df[column]
    numeric = try_numeric(raw)
    if numeric is not None and numeric.notna().any():
        clean = numeric.dropna()
        q25 = float(clean.quantile(0.25))
        q75 = float(clean.quantile(0.75))
        std = float(clean.std(ddof=1)) if len(clean) > 1 else 0.0
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": std,
            "range": float(clean.max() - clean.min()),
            "quartiles": {"25%": q25, "75%": q75},
        }
    values = raw.dropna()
    total = len(values)
    value_counts = values.value_counts()
    counts = {}
    for key, count in value_counts.items():
        counts[_to_native(key)] = int(count)
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    if counts:
        max_count = max(counts.values())
        modes = [k for k, v in counts.items() if v == max_count]
        mode = modes[0] if len(modes) == 1 else modes
    else:
        mode = []
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。method: width 等宽分箱；frequency 等频分箱。"""
    series = numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError("该字段没有有效数值。")
    if series.min() == series.max():
        raise ValueError("该字段所有数值相同，无法分箱。")
    if method == "width":
        categories = pd.cut(series, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率"] = (result["频数"] / total).round(4) if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段间的相关系数矩阵，method 为 pearson 或 spearman。"""
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段计算相关系数。")
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    data = pd.DataFrame({c: numeric_series(df, c) for c in columns})
    return data.corr(method=method).round(4)
