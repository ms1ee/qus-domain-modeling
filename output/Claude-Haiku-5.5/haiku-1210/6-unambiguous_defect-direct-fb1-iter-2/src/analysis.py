"""统计分析与异常值处理模块：描述统计、分布分析、相关系数、IQR/Z-score 异常值处理。"""

import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")
HANDLE_METHODS = ("mark", "remove", "clip", "median")


def _ensure_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _to_numeric(series):
    values = pd.to_numeric(series, errors="coerce").astype(float)
    if values.notna().sum() == 0:
        raise ValueError("该字段不包含可用的数值数据。")
    return values


def _py_scalar(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if hasattr(value, "item") else value


def iqr_bounds(series, k=1.5):
    """计算 IQR 上下界。返回 (下界, 上界, Q1, Q3)。"""
    values = _to_numeric(series).dropna()
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr, q1, q3


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """基于 IQR（四分位距）算法识别数值字段异常值，返回异常值所在的行。"""
    _ensure_column(df, column)
    values = _to_numeric(df[column])
    lower, upper, _, _ = iqr_bounds(df[column])
    mask = values.notna() & ((values < lower) | (values > upper))
    return df.loc[mask].copy()


def get_descriptive_stats(df, column) -> dict:
    """描述性统计。

    数值字段返回键：mean、median、std（样本标准差）、range（极差）、
    quartiles（{"25%": Q1, "75%": Q3}）。
    分类字段返回键：counts（频数字典）、frequencies（频率字典，比例形式）、
    mode（众数，单个值；多个众数时取首个）、unique_count（唯一值数量）。
    """
    _ensure_column(df, column)
    series = df[column]
    is_numeric = (pd.api.types.is_numeric_dtype(series)
                  and not pd.api.types.is_bool_dtype(series))

    if is_numeric:
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有有效数值。")
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }

    non_null = series.dropna()
    total = int(len(non_null))
    value_counts = non_null.value_counts()
    counts = {_py_scalar(key): int(count) for key, count in value_counts.items()}
    frequencies = {key: (count / total if total else 0.0) for key, count in counts.items()}
    if value_counts.empty:
        mode = None
    else:
        top = value_counts.max()
        mode = _py_scalar(value_counts[value_counts == top].index[0])
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df, column, bins=10, method="width") -> pd.DataFrame:
    """数值字段频数分布表。method：width（等宽分箱）或 frequency（等频分箱）。"""
    _ensure_column(df, column)
    if method not in ("width", "frequency"):
        raise ValueError("分箱方式必须为 width 或 frequency。")
    if int(bins) < 1:
        raise ValueError("区间数量必须大于 0。")
    values = _to_numeric(df[column]).dropna()
    if method == "width":
        categories = pd.cut(values, bins=int(bins))
    else:
        categories = pd.qcut(values, q=int(bins), duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    freq = counts.values.astype(int)
    rate = freq / total
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": freq,
        "频率": rate,
    })
    table["累计频数"] = table["频数"].cumsum()
    table["累计频率"] = table["频率"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson") -> pd.DataFrame:
    """计算多个数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段计算相关系数。")
    for column in columns:
        _ensure_column(df, column)
    numeric = pd.DataFrame({column: _to_numeric(df[column]) for column in columns})
    return numeric.corr(method=method)


def zscore_standardize(df, column, threshold=3.0) -> pd.DataFrame:
    """Z-score 标准化：新增标准化列及是否超过阈值的异常标记列。"""
    _ensure_column(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = _to_numeric(df[column])
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        zscores = pd.Series(0.0, index=values.index)
    else:
        zscores = (values - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = zscores.round(4)
    result[f"{column}_zscore异常"] = zscores.abs() > threshold
    return result


def handle_outliers(df, column, method="mark", k=1.5) -> pd.DataFrame:
    """异常值处理（基于 IQR）。

    method：mark（新增是否离群标记列）、remove（删除异常行）、
    clip（截断至上下界）、median（替换为中位数）。
    """
    _ensure_column(df, column)
    if method not in HANDLE_METHODS:
        raise ValueError(f"不支持的异常值处理方式：{method}")
    values = _to_numeric(df[column])
    lower, upper, _, _ = iqr_bounds(df[column], k)
    mask = values.notna() & ((values < lower) | (values > upper))

    result = df.copy()
    if method == "mark":
        result[f"{column}_是否离群"] = mask
    elif method == "remove":
        result = result.loc[~mask].reset_index(drop=True)
    elif method == "clip":
        result[column] = values.clip(lower, upper)
    else:
        result[column] = values.mask(mask, values.median())
    return result
