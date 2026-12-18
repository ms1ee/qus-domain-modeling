"""统计分析模块：描述性统计、IQR异常值检测、频数分布与相关分析。"""
from __future__ import annotations

import pandas as pd


def require_column(df, column):
    """校验字段是否存在。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def require_numeric(df, column):
    """校验字段是否存在且为数值型。"""
    require_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段，无法执行该操作。")


def iqr_bounds(series):
    """计算IQR异常值边界，返回 (下界, 上界, Q1, Q3)。"""
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        raise ValueError("该字段没有有效数值，无法计算IQR。")
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3


def detect_outliers_iqr(df, column):
    """使用IQR算法识别数值字段异常值，返回异常值所在的行。"""
    require_numeric(df, column)
    lower, upper, _, _ = iqr_bounds(df[column])
    values = pd.to_numeric(df[column], errors="coerce")
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """描述性统计。

    数值型返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类型返回: counts, frequencies, mode, unique_count
    """
    require_column(df, column)
    if pd.api.types.is_numeric_dtype(df[column]):
        s = pd.to_numeric(df[column], errors="coerce").dropna()
        if s.empty:
            return {
                "mean": float("nan"),
                "median": float("nan"),
                "std": float("nan"),
                "range": float("nan"),
                "quartiles": {"25%": float("nan"), "75%": float("nan")},
            }
        return {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": float(s.std()),
            "range": float(s.max() - s.min()),
            "quartiles": {
                "25%": float(s.quantile(0.25)),
                "75%": float(s.quantile(0.75)),
            },
        }

    s = df[column].dropna()
    vc = s.value_counts(dropna=True)
    total = int(vc.sum())
    counts = {k: int(v) for k, v in vc.items()}
    frequencies = {k: (int(v) / total if total else 0.0) for k, v in vc.items()}
    mode = vc.index[0] if len(vc) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(vc)),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表，method: width(等宽) / frequency(等频)。"""
    require_numeric(df, column)
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    if method not in ("width", "frequency"):
        raise ValueError("分箱方式必须为 width(等宽) 或 frequency(等频)。")
    s = pd.to_numeric(df[column], errors="coerce").dropna()
    if s.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "width":
        cats = pd.cut(s, bins=bins, include_lowest=True)
    else:
        cats = pd.qcut(s, q=bins, duplicates="drop")
    counts = cats.value_counts().sort_index()
    total = int(counts.sum())
    freq = counts.values / total if total else counts.values
    cum = counts.values.cumsum() / total if total else counts.values
    return pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(v) for v in counts.values],
        "频率": [round(float(v), 4) for v in freq],
        "累计频率": [round(float(v), 4) for v in cum],
    })


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵，method: pearson / spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要选择两个数值字段。")
    for col in columns:
        require_numeric(df, col)
    numeric = df[columns].apply(lambda s: pd.to_numeric(s, errors="coerce"))
    return numeric.corr(method=method)
