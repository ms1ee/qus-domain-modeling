"""统计分析：描述性统计、IQR 异常值检测、频数分布与相关系数。"""

import pandas as pd
from pandas.api import types as ptypes

CATEGORICAL_MAX_UNIQUE = 10
CORRELATION_METHODS = ("pearson", "spearman")
BIN_METHODS = ("width", "frequency")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def is_numeric_series(series):
    """判断序列是否为数值型（布尔型除外）。"""
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _check_numeric(df, column):
    _check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def is_numerical_field(series):
    """数值字段：数值型且唯一值数量多于 10 个；否则视为分类字段。"""
    return is_numeric_series(series) and series.nunique(dropna=True) > CATEGORICAL_MAX_UNIQUE


def _native(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if hasattr(value, "item") else value


def iqr_bounds(series):
    """返回 (下界, 上界, Q1, Q3)，上下界为 Q1-1.5*IQR 与 Q3+1.5*IQR。"""
    values = series.dropna()
    if values.empty:
        nan = float("nan")
        return nan, nan, nan, nan
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    _check_numeric(df, column)
    lower, upper, _, _ = iqr_bounds(df[column])
    series = df[column]
    mask = (series < lower) | (series > upper)
    return df.loc[mask.fillna(False)].copy()


def get_descriptive_stats(df, column):
    """
    描述性统计。
    数值字段（唯一值 > 10）返回 mean/median/std/range/quartiles；
    其他字段视为分类字段，返回 counts/frequencies/mode/unique_count。
    """
    _check_column(df, column)
    series = df[column]
    values = series.dropna()

    if is_numerical_field(series):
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

    value_counts = values.value_counts(sort=True)
    total = int(value_counts.sum())
    counts = {_native(k): int(v) for k, v in value_counts.items()}
    frequencies = {
        _native(k): (int(v) / total if total else 0.0) for k, v in value_counts.items()
    }
    modes = values.mode()
    mode = _native(modes.iloc[0]) if not modes.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表，method 为 width（等宽）或 frequency（等频）。"""
    _check_numeric(df, column)
    if method not in BIN_METHODS:
        raise ValueError("分箱方式必须为 width（等宽）或 frequency（等频）。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数必须为不小于 2 的整数。")

    values = df[column].dropna()
    if values.empty:
        return pd.DataFrame(columns=["interval", "count", "frequency", "cumulative_count"])

    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "interval": [str(interval) for interval in counts.index],
        "count": counts.values.astype(int),
    })
    table["frequency"] = table["count"] / total if total else 0.0
    table["cumulative_count"] = table["count"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("请至少选择两个数值字段。")
    for column in columns:
        _check_numeric(df, column)
    return df[list(columns)].corr(method=method)
