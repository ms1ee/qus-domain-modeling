"""统计分析与异常值检测相关函数。"""
import numpy as np
import pandas as pd

OUTLIER_HANDLINGS = ("mark", "median", "delete")
CORRELATION_METHODS = ("pearson", "spearman")
DISTRIBUTION_METHODS = ("width", "frequency")


def _ensure_numeric(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段，无法进行该分析")


def iqr_outlier_mask(df, column):
    """基于 IQR 算法返回异常值的布尔掩码（下界 Q1-1.5IQR，上界 Q3+1.5IQR）。"""
    _ensure_numeric(df, column)
    series = df[column]
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    return (series < lower) | (series > upper)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段中的异常值，返回异常值所在的行。"""
    mask = iqr_outlier_mask(df, column)
    return df[mask.values].copy()


def zscore_normalize(df, column):
    """Z-score 标准化：(x - 均值) / 标准差，返回 Series。"""
    _ensure_numeric(df, column)
    series = df[column].astype(float)
    std = series.std()
    if pd.isna(std) or std == 0:
        raise ValueError("该字段标准差为0或数据不足，无法进行Z-score标准化")
    return (series - series.mean()) / std


def zscore_outlier_mask(df, column, threshold):
    """依据 Z-score 阈值返回异常值掩码（|z| > threshold）。"""
    if threshold is None or threshold < 0:
        raise ValueError("Z-score 阈值必须为非负数")
    z = zscore_normalize(df, column)
    return z.abs() > threshold


def handle_outliers(df, column, mask, handling):
    """对异常值进行处理：标记 / 用中位数替换 / 删除记录。返回新的 DataFrame。"""
    if handling not in OUTLIER_HANDLINGS:
        raise ValueError("异常值处理方式无效")
    mask_arr = np.asarray(mask, dtype=bool)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_是否异常"] = mask_arr
        return result
    if handling == "median":
        normal_values = result[column][~mask_arr]
        median = normal_values.median()
        if pd.isna(median):
            raise ValueError("无法计算非异常值的中位数")
        result.loc[mask_arr, column] = median
        return result
    return result.loc[~mask_arr].reset_index(drop=True)


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类字段返回: counts, frequencies, mode, unique_count
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    series = df[column]
    if pd.api.types.is_numeric_dtype(series):
        clean = series.dropna()
        if clean.empty:
            raise ValueError("该字段没有有效数值")
        q1 = clean.quantile(0.25)
        q3 = clean.quantile(0.75)
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std()) if len(clean) > 1 else 0.0,
            "range": float(clean.max() - clean.min()),
            "quartiles": {"25%": float(q1), "75%": float(q3)},
        }

    non_null = series.dropna().astype(str)
    counts = non_null.value_counts()
    total = int(counts.sum())
    frequencies = {str(k): (float(v) / total if total else 0.0) for k, v in counts.items()}
    mode = str(counts.index[0]) if not counts.empty else None
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, method="width", bins=10):
    """数值字段频数分布表。method: width(等宽) / frequency(等频)。"""
    _ensure_numeric(df, column)
    if method not in DISTRIBUTION_METHODS:
        raise ValueError("分箱方法无效")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数")
    series = df[column].dropna().astype(float)
    if series.empty:
        raise ValueError("该字段没有有效数值")
    if method == "width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows = [
        {"下界": float(interval.left), "上界": float(interval.right), "频数": int(count)}
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["下界", "上界", "频数"])


def correlation_matrix(df, method="pearson"):
    """计算数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效")
    numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数")
    return numeric.corr(method=method).round(4)
