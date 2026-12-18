"""数据分布分析：频数分布表与相关系数。"""
import pandas as pd
from pandas.api.types import is_numeric_dtype


def frequency_distribution(df: pd.DataFrame, column, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """数值字段频数分布表。method: "width" 等宽分箱；"frequency" 等频分箱。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if bins < 1:
        raise ValueError("分组数必须为正整数")
    series = pd.to_numeric(df[column], errors="coerce").dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有可用的数值数据")
    if method == "width":
        cats = pd.cut(series, bins=bins, include_lowest=True)
    elif method == "frequency":
        cats = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError("分组方式无效")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(v) for v in counts.values],
    })
    table["频率"] = table["频数"] / total if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df: pd.DataFrame, columns=None, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵。method: "pearson" 或 "spearman"。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman")
    if columns is None:
        columns = [c for c in df.columns if is_numeric_dtype(df[c])]
    columns = list(columns)
    for c in columns:
        if c not in df.columns:
            raise KeyError(f"字段不存在：{c}")
    if len(columns) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数")
    numeric = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    return numeric.corr(method=method)
