"""统计分析模块：描述性统计、频数分布、相关系数、IQR异常值检测与Z-score。"""
import numpy as np
import pandas as pd

CORR_METHODS = ("pearson", "spearman")
BIN_METHODS = ("width", "freq")


def is_numeric_column(series):
    """判断字段是否为数值型（布尔型除外）。"""
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    if pd.api.types.is_datetime64_any_dtype(series):
        return False
    non_null = series.dropna()
    if non_null.empty:
        return False
    converted = pd.to_numeric(non_null, errors="coerce")
    return bool(converted.notna().all())


def numeric_series(df, column):
    """返回字段的浮点数序列，无法转换的值为 NaN。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
        series = pd.to_numeric(series, errors="coerce")
    return series.astype(float)


def compute_iqr_bounds(df, column):
    """计算IQR异常值判定的下界与上界：[Q1-1.5*IQR, Q3+1.5*IQR]。"""
    values = numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段「{column}」不存在有效数值，无法计算四分位距。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用IQR算法识别数值字段的异常值，返回异常值所在的行。"""
    lower, upper = compute_iqr_bounds(df, column)
    values = numeric_series(df, column)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df[mask.values].copy()


def zscore_series(df, column):
    """计算Z-score标准化结果（(x-均值)/标准差）。标准差为0时结果全为0。"""
    values = numeric_series(df, column)
    std = values.std()
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.notna(), 0.0, np.nan), index=values.index)
    return (values - values.mean()) / std


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类字段返回: counts, frequencies, mode, unique_count
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if is_numeric_column(series):
        values = numeric_series(df, column).dropna()
        if values.empty:
            raise ValueError("该字段没有有效数值。")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    non_null = series.dropna()
    total = len(non_null)
    value_counts = non_null.value_counts()
    counts = {key: int(count) for key, count in value_counts.items()}
    frequencies = {key: (int(count) / total if total else 0.0) for key, count in value_counts.items()}
    mode = value_counts.index[0] if len(value_counts) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(value_counts)),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表，method: width（等宽分箱）或 freq（等频分箱）。"""
    if method not in BIN_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": (counts.values / total).round(4),
        "累计频数": cumulative.values.astype(int),
        "累计频率": (cumulative.values / total).round(4),
    })


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORR_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("相关分析至少需要选择两个数值字段。")
    data = pd.DataFrame({str(col): numeric_series(df, col) for col in columns})
    return data.corr(method=method).round(4)
