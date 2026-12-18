"""统计分析模块：异常值检测、描述性统计、频率分布与相关性分析。"""
import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")


def _is_numeric(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _check_numeric(df, column):
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段。")


def iqr_bounds(series):
    """返回 IQR 算法的下界与上界 (Q1 - 1.5*IQR, Q3 + 1.5*IQR)。"""
    values = series.dropna()
    if values.empty:
        raise ValueError("字段没有有效数据，无法计算 IQR。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的行。"""
    _check_numeric(df, column)
    lower, upper = iqr_bounds(df[column])
    mask = (df[column] < lower) | (df[column] > upper)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """数值字段：均值、中位数、标准差、极差、分位数；分类字段：频数、频率、众数、唯一值数量。"""
    _check_column(df, column)
    s = df[column]
    if _is_numeric(s):
        values = s.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数据。")
        std = values.std(ddof=1)
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": 0.0 if pd.isna(std) else float(std),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    valid = s.dropna()
    if valid.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")
    value_counts = valid.value_counts()
    total = int(value_counts.sum())
    counts = {}
    frequencies = {}
    for key, cnt in value_counts.items():
        k = str(key)
        counts[k] = int(cnt)
        frequencies[k] = float(cnt) / total
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": str(value_counts.index[0]),
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df, column, method="equal_width", bin_count=10):
    """生成数值字段频率分布表，支持等宽(equal_width)与等频(equal_frequency)分箱。"""
    _check_numeric(df, column)
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方式: {method}")
    bin_count = int(bin_count)
    if bin_count < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")
    if method == "equal_width":
        cats = pd.cut(values, bins=bin_count, include_lowest=True)
    else:
        cats = pd.qcut(values, q=bin_count, duplicates="drop")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    freq_values = counts.values
    rates = freq_values / total if total else [0.0] * len(freq_values)
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(x) for x in freq_values],
        "频率": [float(r) for r in rates],
    })
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_coefficient(df, column_a, column_b, method="pearson"):
    """计算两个数值字段之间的相关系数，返回 {'method', 'coefficient'}。"""
    _check_numeric(df, column_a)
    _check_numeric(df, column_b)
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    pair = df[[column_a, column_b]].dropna()
    if len(pair) < 2:
        raise ValueError("有效数据不足两条，无法计算相关系数。")
    coef = pair[column_a].astype(float).corr(pair[column_b].astype(float), method=method)
    return {"method": method, "coefficient": float(coef)}


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    for c in columns:
        _check_numeric(df, c)
    return df[list(columns)].astype(float).corr(method=method)
