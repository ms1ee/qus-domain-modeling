"""统计分析模块：异常检测、描述性统计、频数分布与相关系数。"""

import pandas as pd

import data_processor as dp

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")


def _to_python(value):
    return value.item() if hasattr(value, "item") else value


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    mask = dp.outlier_mask(df, column, method="iqr")
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段（唯一值超过 10 个）返回：
        mean, median, std, range, quartiles({"25%": ..., "75%": ...})
    其余字段（分类字段）返回：
        counts, frequencies, mode, unique_count
    """
    dp.require_column(df, column)
    series = df[column]
    if dp.is_numerical_stat_field(series):
        values = series.dropna().astype(float)
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    values = series.dropna()
    value_counts = values.value_counts()
    total = int(value_counts.sum())
    counts = {_to_python(key): int(count) for key, count in value_counts.items()}
    frequencies = {
        _to_python(key): (int(count) / total if total else 0.0)
        for key, count in value_counts.items()
    }
    mode = _to_python(value_counts.index[0]) if len(value_counts) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """生成数值字段频数分布表（等宽或等频分箱）。"""
    dp.require_numeric_column(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式必须为 width（等宽）或 frequency（等频）。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数量必须为不小于 2 的整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值，无法生成频数分布。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.astype(int).values,
    })
    table["频率"] = table["频数"] / total if total else 0.0
    table["累计频率"] = table["频率"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要选择 2 个数值字段。")
    for column in columns:
        dp.require_numeric_column(df, column)
    return df[list(columns)].astype(float).corr(method=method)
