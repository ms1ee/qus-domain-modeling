"""统计分析模块：描述统计、IQR异常值检测、Z-score、频数分布与相关性分析。"""

import numpy as np
import pandas as pd

NUMERIC_CONVERSION_THRESHOLD = 0.95


def _check_dataframe(df):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("输入数据必须为 pandas.DataFrame 类型。")


def _check_column(df, column):
    _check_dataframe(df)
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def is_numeric_column(series):
    """判断序列是否为数值型（布尔型不视为数值型）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def to_key_text(value):
    """将任意取值转换为统计、拆分使用的文本键。"""
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    return str(value)


def _to_python_scalar(value):
    """将 numpy 标量转换为 Python 原生类型，其余原样返回。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def _to_numeric(df, column):
    """将字段转换为浮点数序列；若字段大多数值不可转换为数字则报错。"""
    series = df[column]
    if is_numeric_column(series):
        return series.astype(float)
    valid_original = int(series.notna().sum())
    if valid_original == 0:
        raise ValueError(f"字段“{column}”没有有效数据。")
    coerced = pd.to_numeric(series, errors="coerce")
    if int(coerced.notna().sum()) < valid_original * NUMERIC_CONVERSION_THRESHOLD:
        raise ValueError(f"字段“{column}”不是数值型字段。")
    return coerced.astype(float)


def iqr_bounds(series):
    """返回 IQR 方法的下界与上界：[Q1-1.5*IQR, Q3+1.5*IQR]。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("没有有效数值，无法计算四分位距。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行（DataFrame）。"""
    _check_column(df, column)
    values = _to_numeric(df, column)
    lower, upper = iqr_bounds(values)
    mask = ((values < lower) | (values > upper)).fillna(False).to_numpy(dtype=bool)
    return df.loc[mask].copy()


def compute_zscore(df, column):
    """计算Z-score标准化值（样本标准差），缺失值保持为缺失。"""
    _check_column(df, column)
    values = _to_numeric(df, column)
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        result = pd.Series(0.0, index=values.index)
    else:
        result = (values - mean) / std
    return result.where(values.notna())


def get_descriptive_stats(df, column):
    """
    描述统计。
    数值字段返回：mean, median, std(样本标准差), range, quartiles({"25%", "75%"})
    分类字段返回：
      counts(取值->频数)、frequencies(取值->频率比率)、
      mode(唯一众数时为该取值本身；存在并列众数时为众数列表，保留原始取值)、
      unique_count(非空唯一值个数)
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        values = _to_numeric(df, column).dropna()
        if values.empty:
            raise ValueError("该字段没有有效数值。")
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

    # 分类字段：仅统计实际出现的取值（排除 category 类型中未使用的类别）
    valid = series.dropna()
    if valid.empty:
        raise ValueError("该字段没有有效数据。")
    if isinstance(valid.dtype, pd.CategoricalDtype):
        valid = valid.astype(object)
    counts_series = valid.value_counts(sort=True)
    counts_series = counts_series[counts_series > 0]
    total = int(counts_series.sum())
    counts = {}
    frequencies = {}
    for value, count in counts_series.items():
        key = _to_python_scalar(value)
        counts[key] = int(count)
        frequencies[key] = float(count) / total
    max_count = int(counts_series.max())
    mode_list = [key for key, count in counts.items() if count == max_count]
    mode = mode_list[0] if len(mode_list) == 1 else mode_list
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。method: width=等宽分箱，freq=等频分箱。"""
    _check_column(df, column)
    if method not in ("width", "freq"):
        raise ValueError("分箱方式仅支持 width（等宽）或 freq（等频）。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数必须为不小于2的整数。")
    values = _to_numeric(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法分箱。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = pd.Series(categories).value_counts(sort=False).sort_index()
    total = int(counts.sum())
    ratios = counts.to_numpy(dtype=float) / total if total else counts.to_numpy(dtype=float)
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.to_numpy(dtype=int),
        "频率": ratios,
        "累计频数": counts.cumsum().to_numpy(dtype=int),
    })


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    _check_dataframe(df)
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns is None:
        columns = [c for c in df.columns if is_numeric_column(df[c])]
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    for column in columns:
        _check_column(df, column)
    numeric = pd.DataFrame({c: _to_numeric(df, c).to_numpy() for c in columns})
    return numeric.corr(method=method)
