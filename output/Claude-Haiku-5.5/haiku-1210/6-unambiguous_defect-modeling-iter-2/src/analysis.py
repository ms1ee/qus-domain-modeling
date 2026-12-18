"""统计分析与异常值检测模块：描述性统计、频数分布、相关系数及异常值检测。"""
import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def numeric_series(df, column):
    """将字段转换为数值序列（无法转换的值为 NaN）。若字段没有任何有效数值则报错。"""
    _check_column(df, column)
    series = pd.to_numeric(df[column], errors="coerce")
    if series.notna().sum() == 0:
        raise ValueError(f"字段 {column} 不是数值型字段或没有有效数值")
    return series


def _is_numeric_column(series):
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    non_null = series.dropna()
    if non_null.empty:
        return False
    converted = pd.to_numeric(non_null, errors="coerce")
    return bool(converted.notna().all())


def iqr_bounds(series):
    """返回 IQR 方法的下界与上界（下界 = Q1 - 1.5*IQR，上界 = Q3 + 1.5*IQR）。"""
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def iqr_outlier_mask(df, column):
    """IQR 异常值布尔掩码。"""
    series = numeric_series(df, column)
    lower, upper = iqr_bounds(series.dropna())
    return ((series < lower) | (series > upper)).astype(bool)


def zscore_outlier_mask(df, column, threshold=3.0):
    """Z-score 异常值布尔掩码（|z| > threshold）。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于0")
    series = numeric_series(df, column)
    mean = series.mean()
    std = series.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(False, index=df.index)
    z = (series - mean) / std
    return (z.abs() > threshold).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    mask = iqr_outlier_mask(df, column)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """
    计算字段描述性统计。
    数值字段返回: mean, median, std(样本标准差), range, quartiles({"25%", "75%"})。
    分类字段返回: counts, frequencies(比率), mode(众数列表), unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric_column(series):
        values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值")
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

    valid = series.dropna()
    total = int(valid.size)
    counts_series = valid.astype(str).value_counts()
    counts = {str(k): int(v) for k, v in counts_series.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    if counts_series.empty:
        modes = []
    else:
        top = counts_series.max()
        modes = [str(k) for k, v in counts_series.items() if v == top]
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": modes,
        "unique_count": int(counts_series.size),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """数值字段频数分布表，支持等宽分箱与等频分箱。"""
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方法：{method}")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数")
    values = numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows = [
        {"lower": float(interval.left), "upper": float(interval.right), "count": int(count)}
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["lower", "upper", "count"])


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    unique_columns = list(dict.fromkeys(columns))
    if len(unique_columns) < 2:
        raise ValueError("计算相关系数至少需要两个不同的数值字段")
    data = pd.DataFrame({c: numeric_series(df, c) for c in unique_columns})
    return data.corr(method=method)
