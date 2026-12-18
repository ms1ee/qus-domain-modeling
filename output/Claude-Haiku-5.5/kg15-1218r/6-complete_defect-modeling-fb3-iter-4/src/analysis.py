"""统计分析：描述性统计、IQR 异常值检测、频数分布与相关系数。"""
import pandas as pd

VALID_BINNING = ("equal_width", "equal_frequency")
VALID_CORRELATION = ("pearson", "spearman")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _is_numeric(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def iqr_bounds(series):
    """计算 IQR 上下界，返回 (下界, 上界, Q1, Q3)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("字段中没有有效的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3


def detect_outliers_iqr(df, column):
    """使用 IQR 算法（1.5 倍四分位距）识别数值字段中的异常值行。"""
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段，无法进行 IQR 异常值检测。")
    lower, upper, _, _ = iqr_bounds(df[column])
    series = df[column]
    mask = (series < lower) | (series > upper)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """计算描述性统计。

    数值型返回 mean、median、std、range、quartiles；
    分类型返回 counts、frequencies、mode、unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }
    values = series.dropna().astype(str)
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效取值。")
    counts = values.value_counts()
    total = int(counts.sum())
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(counts.size),
    }


def frequency_distribution(series, method="equal_width", bins=10):
    """数值字段频数分布表，支持等宽（equal_width）与等频（equal_frequency）分箱。"""
    if method not in VALID_BINNING:
        raise ValueError("分箱方法必须为 equal_width 或 equal_frequency。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数量必须为不小于 2 的整数。")
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("字段中没有有效的数值数据。")
    if values.nunique() < 2:
        raise ValueError("字段取值过于集中，无法进行分箱。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows = [
        {"区间下限": float(interval.left), "区间上限": float(interval.right), "频数": int(n)}
        for interval, n in counts.items()
    ]
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数"])


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in VALID_CORRELATION:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if columns:
        for col in columns:
            _check_column(df, col)
        numeric = df[list(columns)]
    else:
        numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    return numeric.corr(method=method)
