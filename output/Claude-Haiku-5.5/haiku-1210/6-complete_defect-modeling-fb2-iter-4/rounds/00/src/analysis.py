"""统计分析模块：IQR异常值检测、描述性统计、频数分布与相关系数。"""
import numpy as np
import pandas as pd
from pandas.api import types as ptypes

IQR_MULTIPLIER = 1.5
CORRELATION_METHODS = ("pearson", "spearman")


def to_python_scalar(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def require_column(df, column):
    """校验字段是否存在。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def to_numeric_if_possible(series):
    """若字段可视为数值型，则返回 float 类型的 Series（索引不变）；否则返回 None。"""
    if (ptypes.is_bool_dtype(series) or ptypes.is_datetime64_any_dtype(series)
            or ptypes.is_timedelta64_dtype(series)):
        return None
    if ptypes.is_numeric_dtype(series):
        return series.astype(float)
    non_null = series.dropna()
    if non_null.empty:
        return None
    try:
        converted = pd.to_numeric(series, errors="coerce")
    except (TypeError, ValueError):
        return None
    if converted.notna().sum() == non_null.shape[0]:
        return converted.astype(float)
    return None


def numeric_column_names(df):
    """返回所有数值型字段名称列表。"""
    return [c for c in df.columns if to_numeric_if_possible(df[c]) is not None]


def get_numeric_series(df, column):
    """获取数值型字段；若字段不是数值型则抛出 ValueError。"""
    require_column(df, column)
    numeric = to_numeric_if_possible(df[column])
    if numeric is None:
        raise ValueError(f"字段 {column} 不是数值型字段")
    return numeric


def iqr_bounds(df, column):
    """计算 IQR 统计量，返回 (Q1, Q3, 下界, 上界)。"""
    values = get_numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值，无法计算IQR")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def outlier_mask(df, column):
    """返回与 df 索引对齐的布尔序列，True 表示异常值。"""
    numeric = get_numeric_series(df, column)
    _, _, lower, upper = iqr_bounds(df, column)
    mask = (numeric < lower) | (numeric > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常记录所组成的 DataFrame。"""
    mask = outlier_mask(df, column)
    return df[mask.values].copy()


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类字段返回: counts, frequencies, mode, unique_count
    """
    require_column(df, column)
    series = df[column]
    numeric = to_numeric_if_possible(series)
    if numeric is not None:
        values = numeric.dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值")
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
    valid = series.dropna()
    counts = valid.value_counts()
    total = int(counts.sum())
    counts_dict = {to_python_scalar(k): int(v) for k, v in counts.items()}
    frequencies = {
        to_python_scalar(k): (int(v) / total if total else 0.0)
        for k, v in counts.items()
    }
    mode = to_python_scalar(counts.index[0]) if len(counts) else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df, column, method="width", bins=10):
    """数值字段频数分布。method: width（等宽分箱）或 frequency（等频分箱）。"""
    values = get_numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    if method == "width":
        binned = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        binned = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法无效，可选 width（等宽）或 frequency（等频）")
    counts = binned.value_counts(sort=False)
    rows = [
        {"lowerBound": float(interval.left), "upperBound": float(interval.right), "count": int(count)}
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["lowerBound", "upperBound", "count"])


def correlation_coefficient(df, column_a, column_b, method="pearson"):
    """计算两个数值字段的相关系数（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选 pearson 或 spearman")
    a = get_numeric_series(df, column_a).reset_index(drop=True)
    b = get_numeric_series(df, column_b).reset_index(drop=True)
    pair = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本不足（至少需要3条非缺失记录）")
    value = pair["a"].corr(pair["b"], method=method)
    if pd.isna(value):
        raise ValueError("无法计算相关系数（字段可能为常数）")
    return float(value)


def correlation_matrix(df, method="pearson"):
    """计算所有数值字段之间的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选 pearson 或 spearman")
    cols = numeric_column_names(df)
    if len(cols) < 2:
        raise ValueError("数值字段不足两个，无法计算相关矩阵")
    data = pd.DataFrame({c: to_numeric_if_possible(df[c]).reset_index(drop=True) for c in cols})
    return data.corr(method=method)
