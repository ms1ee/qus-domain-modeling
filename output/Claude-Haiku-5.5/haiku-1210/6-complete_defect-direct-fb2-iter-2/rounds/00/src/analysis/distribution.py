"""数据分布分析：频数分布与相关系数。"""
import pandas as pd

from src.analysis._common import ensure_numeric_column, is_numeric_column

BIN_METHODS = ("width", "frequency")


def frequency_distribution(df, column, bins=10, method="width"):
    """生成数值字段的频数分布表。

    method: "width" 等宽分箱，"frequency" 等频分箱。
    """
    ensure_numeric_column(df, column)
    if method not in BIN_METHODS:
        raise ValueError("分箱方法仅支持 width（等宽）或 frequency（等频）。")
    if not isinstance(bins, int) or isinstance(bins, bool) or bins < 2:
        raise ValueError("分箱数必须为不小于 2 的整数。")

    clean = df[column].dropna()
    if clean.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")

    if method == "width":
        categories = pd.cut(clean, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(clean, q=bins, duplicates="drop")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = (table["频数"] / total).round(4) if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    table["累计频率"] = (table["累计频数"] / total).round(4) if total else 0.0
    return table


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns is None:
        cols = [c for c in df.columns if is_numeric_column(df[c])]
    else:
        cols = list(columns)
        for c in cols:
            ensure_numeric_column(df, c)
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return df[cols].corr(method=method).round(4)
