"""统计分析模块：异常值检测（IQR）、描述性统计、频数分布与相关系数。"""
import numpy as np
import pandas as pd


def _ensure_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须为 pandas.DataFrame 类型")
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _py(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def is_numeric_column(df, column):
    """判断字段是否为数值型（布尔型不视为数值型）。"""
    series = df[column]
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _numeric_series(df, column):
    _ensure_column(df, column)
    if not is_numeric_column(df, column):
        raise ValueError(f"字段 {column} 不是数值型字段")
    return df[column]


def iqr_bounds(series):
    """返回 IQR 算法的下界与上界 (lower, upper)，无有效数据时返回 (nan, nan)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return np.nan, np.nan
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def outlier_mask(series):
    """返回与 series 等长的布尔掩码，True 表示 IQR 异常值。"""
    lower, upper = iqr_bounds(series)
    values = pd.to_numeric(series, errors="coerce")
    if np.isnan(lower):
        return pd.Series(False, index=series.index)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段中的异常值，返回异常值所在的行。"""
    _numeric_series(df, column)
    mask = outlier_mask(df[column])
    return df[mask.to_numpy()].copy()


def get_descriptive_stats(df, column):
    """
    计算描述性统计量。
    数值型字段返回：mean, median, std, range, quartiles({"25%", "75%"})
    分类型字段返回：counts, frequencies, mode, unique_count
    """
    _ensure_column(df, column)
    series = df[column]
    if is_numeric_column(df, column):
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            return {
                "mean": None,
                "median": None,
                "std": None,
                "range": None,
                "quartiles": {"25%": None, "75%": None},
            }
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

    valid = series.dropna()
    counts = valid.value_counts()
    total = int(counts.sum())
    return {
        "counts": {_py(k): int(v) for k, v in counts.items()},
        "frequencies": {_py(k): (int(v) / total if total else 0.0) for k, v in counts.items()},
        "mode": _py(counts.index[0]) if len(counts) > 0 else None,
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="equal_width"):
    """数值字段频数分布表，method 可为 equal_width（等宽）或 equal_freq（等频）。"""
    values = pd.to_numeric(_numeric_series(df, column), errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有有效的数值数据")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "equal_freq":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = len(values)
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = table["频数"] / total
    table["累计频数"] = table["频数"].cumsum()
    table["累计频率"] = table["累计频数"] / total
    return table


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵，method 可为 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段")
    for col in columns:
        _numeric_series(df, col)
    sub = pd.DataFrame({col: pd.to_numeric(df[col], errors="coerce") for col in columns})
    return sub.corr(method=method)
</parser_error>
