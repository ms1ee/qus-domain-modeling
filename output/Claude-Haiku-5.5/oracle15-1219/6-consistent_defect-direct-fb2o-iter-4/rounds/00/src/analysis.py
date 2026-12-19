"""统计分析：异常值检测、描述性统计、频数分布与相关系数。"""
import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

CATEGORICAL_THRESHOLD = 10
CORRELATION_METHODS = ("pearson", "spearman")
BIN_METHODS = ("width", "frequency")


def is_numeric_column(series):
    """判断字段是否为数值类型（布尔字段除外）。"""
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def is_numerical_field(series):
    """数值型字段：数值类型且唯一值数量大于 10。"""
    return is_numeric_column(series) and series.dropna().nunique() > CATEGORICAL_THRESHOLD


def is_categorical_field(series):
    """分类字段：数值类型且唯一值数量不超过 10。"""
    return is_numeric_column(series) and series.dropna().nunique() <= CATEGORICAL_THRESHOLD


def _to_python(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if hasattr(value, "item") else value


def iqr_bounds(series):
    """计算 IQR 异常值判定上下界，返回 (下界, 上界)。无有效数据时返回 (nan, nan)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return np.nan, np.nan
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    values = pd.to_numeric(df[column], errors="coerce")
    lower, upper = iqr_bounds(values)
    if pd.isna(lower) or pd.isna(upper):
        return df.iloc[0:0].copy()
    mask = (values < lower) | (values > upper)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """计算字段描述性统计。

    数值型字段（唯一值 > 10）返回 mean、median、std、range、quartiles。
    分类字段（数值型且唯一值 <= 10）返回 counts、frequencies、mode、unique_count。
    文本字段返回 unique_count、mode。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]

    if not is_numeric_column(series):
        non_null = series.dropna()
        counts_series = non_null.value_counts(sort=True)
        mode = _to_python(counts_series.index[0]) if len(counts_series) else None
        return {"unique_count": int(counts_series.size), "mode": mode}

    distinct = int(series.dropna().nunique())
    if distinct > CATEGORICAL_THRESHOLD:
        values = pd.to_numeric(series, errors="coerce").dropna()
        quartiles = values.quantile([0.25, 0.75])
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.iloc[0]),
                "75%": float(quartiles.iloc[1]),
            },
        }

    non_null = series.dropna()
    counts_series = non_null.value_counts(sort=True)
    total = int(counts_series.sum())
    counts = {_to_python(k): int(v) for k, v in counts_series.items()}
    frequencies = {
        _to_python(k): (int(v) / total if total else 0.0)
        for k, v in counts_series.items()
    }
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(series, bins=10, method="width"):
    """数值字段频数分布表。

    method: "width" 等宽分箱（pd.cut）；"frequency" 等频分箱（pd.qcut）。
    返回列：区间、频数、频率（小数，0~1）。
    """
    if method not in BIN_METHODS:
        raise ValueError("分箱方式必须为 width（等宽）或 frequency（等频）。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数必须为不小于 2 的整数。")
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值数据。")
    if method == "width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = float(len(values))
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total,
    })


def correlation_matrix(df, method="pearson", columns=None):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if columns is None:
        columns = [c for c in df.columns if is_numeric_column(df[c])]
    if len(columns) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    numeric = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    return numeric.corr(method=method)
