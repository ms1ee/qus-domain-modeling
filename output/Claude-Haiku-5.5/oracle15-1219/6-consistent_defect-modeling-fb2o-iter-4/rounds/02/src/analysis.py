"""统计分析模块：字段类型识别、描述性统计、异常值检测、Z-score、频数分布与相关系数。"""

import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

CATEGORICAL_THRESHOLD = 10   # 取值数不超过该值的数值字段同时提供分类统计
IQR_MULTIPLIER = 1.5
DATE_SAMPLE_SIZE = 200
DATE_PARSE_RATIO = 0.9
NUMERIC_PARSE_RATIO = 0.99


def is_numeric_column(series):
    """是否为数值字段（布尔字段不视为数值）。"""
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def numeric_view(series):
    """返回数值化视图：原本为数值的字段直接返回；文本形式的数字会被转换。

    无法视为数值的字段返回 None。
    """
    if is_numeric_column(series):
        return series
    if is_bool_dtype(series) or is_datetime64_any_dtype(series):
        return None
    non_null = series.dropna()
    if non_null.empty:
        return None
    converted = pd.to_numeric(non_null, errors="coerce")
    if converted.notna().mean() >= NUMERIC_PARSE_RATIO:
        return pd.to_numeric(series, errors="coerce")
    return None


def field_type(series):
    """识别字段数据类型：'数值' / '日期' / '文本'。文本字段不作为分类字段。"""
    if is_datetime64_any_dtype(series):
        return "日期"
    if is_numeric_column(series):
        return "数值"
    non_null = series.dropna()
    if non_null.empty:
        return "文本"
    sample = non_null.head(DATE_SAMPLE_SIZE)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().mean() >= DATE_PARSE_RATIO:
            return "日期"
    except (TypeError, ValueError, OverflowError):
        pass
    return "文本"


def is_categorical(series):
    """数值字段且取值数不超过阈值时为分类字段；文本字段不是分类字段。"""
    if not is_numeric_column(series):
        return False
    return int(series.nunique(dropna=True)) <= CATEGORICAL_THRESHOLD


def _numeric_values(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(df, column):
    """返回 (下界, 上界, Q1, Q3)，基于 IQR 算法。"""
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有可用的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    lower = q1 - IQR_MULTIPLIER * iqr
    upper = q3 + IQR_MULTIPLIER * iqr
    return lower, upper, q1, q3


def iqr_outlier_mask(df, column):
    """IQR 异常值布尔掩码。"""
    lower, upper, _, _ = iqr_bounds(df, column)
    values = _numeric_values(df, column)
    return ((values < lower) | (values > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常记录行。"""
    mask = iqr_outlier_mask(df, column)
    return df[mask].copy()


def zscore_series(df, column):
    """计算 Z-score 标准化序列：(x - 均值) / 标准差。"""
    values = _numeric_values(df, column)
    mean = values.mean()
    std = values.std()
    if pd.isna(std) or std == 0:
        return values * 0.0
    return (values - mean) / std


def zscore_outlier_mask(df, column, threshold):
    """|Z| 超过阈值的记录掩码。"""
    z = zscore_series(df, column)
    return (z.abs() > threshold).fillna(False).astype(bool)


def get_descriptive_stats(df, column) -> dict:
    """描述性统计。

    数值字段始终返回数值统计：mean, median, std, range, quartiles({"25%", "75%"})。
    取值数不超过 10 的数值字段同时附带分类统计：counts, frequencies, mode, unique_count。
    文本字段只返回分类统计：counts, frequencies, mode, unique_count。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    numeric = numeric_view(series)
    result = {}

    if numeric is not None:
        values = numeric.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值。")
        result.update({
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        })
        if int(values.nunique()) > CATEGORICAL_THRESHOLD:
            return result

    non_null = series.dropna()
    total = len(non_null)
    value_counts = non_null.value_counts()
    counts = {str(k): int(v) for k, v in value_counts.items()}
    frequencies = {str(k): (int(v) / total if total else 0.0) for k, v in value_counts.items()}
    mode = str(value_counts.index[0]) if not value_counts.empty else None
    result.update({
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    })
    return result


def frequency_distribution(df, column, method="equal_width", bins=10) -> pd.DataFrame:
    """数值字段频数分布表。method: equal_width（等宽）或 equal_frequency（等频）。"""
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有可用的数值数据。")
    if values.nunique() < 2:
        raise ValueError("字段取值过少，无法进行分箱。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式无效，可选：equal_width 或 equal_frequency。")
    counts = categories.value_counts(sort=False)
    rows = [
        {"区间下限": float(interval.left), "区间上限": float(interval.right), "频数": int(count)}
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数"])


def correlation_matrix(df, method="pearson") -> pd.DataFrame:
    """数值字段之间的相关系数矩阵，method 可为 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，可选：pearson 或 spearman。")
    columns = [c for c in df.columns if is_numeric_column(df[c])]
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return df[columns].corr(method=method)
