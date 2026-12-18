"""统计分析模块：异常值检测、描述性统计、频数分布与相关系数。"""
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

IQR_MULTIPLIER = 1.5


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def _check_numeric(df, column):
    _check_column(df, column)
    series = df[column]
    if not is_numeric_dtype(series) or is_bool_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值类型")


def _is_numeric(series):
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def numeric_columns(df):
    """返回所有数值字段名称列表。"""
    return [c for c in df.columns if _is_numeric(df[c])]


def iqr_bounds(series):
    """计算 IQR 上下界，返回 (下界, 上界, Q1, Q3)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr, q1, q3


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在行。"""
    _check_numeric(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    lower, upper, _, _ = iqr_bounds(values)
    mask = (values < lower) | (values > upper)
    return df[mask.fillna(False).astype(bool)].copy()


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean, median, std（样本标准差）, range, quartiles。
    分类字段返回：counts, frequencies, mode, unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric(series):
        values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值")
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

    values = series.dropna()
    total = len(values)
    if total == 0:
        raise ValueError(f"字段 '{column}' 没有有效数据")
    counts_series = values.value_counts()
    counts = {str(k): int(v) for k, v in counts_series.items()}
    frequencies = {str(k): float(v) / total for k, v in counts_series.items()}
    max_count = counts_series.max()
    mode = [str(k) for k, v in counts_series.items() if v == max_count]
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts_series)),
    }


def frequency_distribution(df, column, method="width", bins=10):
    """数值字段频数分布表。method: width（等宽）/ frequency（等频）。"""
    _check_numeric(df, column)
    if bins < 1:
        raise ValueError("分箱数量必须为正整数")
    values = pd.to_numeric(df[column], errors="coerce").dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据")
    if method == "width":
        cut = pd.cut(values, bins=bins)
    elif method == "frequency":
        cut = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）")
    counts = cut.value_counts(sort=False)
    total = len(values)
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": float(count) / total,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率"])


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段间的相关系数矩阵。method: pearson / spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman")
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段")
    for column in columns:
        _check_numeric(df, column)
    return df[list(columns)].corr(method=method)
