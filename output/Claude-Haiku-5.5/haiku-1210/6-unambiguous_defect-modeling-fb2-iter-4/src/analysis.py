"""统计分析模块：异常值检测、描述性统计、数据分布分析与相关分析。"""

import math

import pandas as pd

IQR_MULTIPLIER = 1.5
DISTRIBUTION_METHODS = ("width", "frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _numeric_values(df, column):
    _check_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(df, column):
    """返回 IQR 方法的下界与上界 (lower, upper)。"""
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 中没有可用的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def outlier_mask_iqr(df, column):
    """返回与 df 索引对齐的布尔序列，True 表示 IQR 异常值。"""
    lower, upper = iqr_bounds(df, column)
    values = _numeric_values(df, column)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    mask = outlier_mask_iqr(df, column)
    return df.loc[mask].copy()


def zscore_stats(df, column):
    """返回 (均值, 样本标准差)。"""
    values = _numeric_values(df, column).dropna()
    if len(values) < 2:
        raise ValueError(f"字段 {column} 的有效数值不足 2 个，无法计算标准差。")
    return float(values.mean()), float(values.std(ddof=1))


def zscore_values(df, column) -> pd.Series:
    """计算 Z-score 标准化值（样本标准差）。标准差为 0 时返回 0（缺失保持缺失）。"""
    values = _numeric_values(df, column)
    mean, std = zscore_stats(df, column)
    if std == 0 or math.isnan(std):
        return values * 0.0
    return (values - mean) / std


def zscore_outlier_mask(df, column, threshold) -> pd.Series:
    """|Z| 超过阈值的记录标记为异常。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    z = zscore_values(df, column)
    return (z.abs() > threshold).fillna(False).astype(bool)


def _numeric_summary(values):
    if values.empty:
        return {
            "mean": float("nan"),
            "median": float("nan"),
            "std": float("nan"),
            "range": float("nan"),
            "quartiles": {"25%": float("nan"), "75%": float("nan")},
        }
    return {
        "mean": float(values.mean()),
        "median": float(values.median()),
        "std": float(values.std(ddof=1)) if len(values) > 1 else float("nan"),
        "range": float(values.max() - values.min()),
        "quartiles": {
            "25%": float(values.quantile(0.25)),
            "75%": float(values.quantile(0.75)),
        },
    }


def _categorical_summary(series):
    non_null = series.dropna()
    total = len(non_null)
    labels = non_null.astype(str)
    counts_series = labels.value_counts()
    counts = {str(key): int(value) for key, value in counts_series.items()}
    frequencies = {key: (value / total if total else 0.0) for key, value in counts.items()}
    mode = ""
    if not counts_series.empty:
        top = counts_series.max()
        candidates = {str(key) for key, value in counts_series.items() if value == top}
        # 并列众数时取在数据中首次出现的取值，保证结果确定
        for value in labels.drop_duplicates():
            if value in candidates:
                mode = value
                break
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(labels.nunique()),
    }


def get_descriptive_stats(df, column) -> dict:
    """数值字段返回 mean/median/std/range/quartiles；分类字段返回 counts/frequencies/mode/unique_count。"""
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return _numeric_summary(pd.to_numeric(series, errors="coerce").dropna())
    return _categorical_summary(series)


def frequency_distribution(df, column, bins=10, method="width") -> pd.DataFrame:
    """数值字段频数分布表，method: width（等宽）或 frequency（等频）。"""
    if method not in DISTRIBUTION_METHODS:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 中没有可用的数值数据。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = len(values)
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": count / total,
            "累计频数": cumulative,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率", "累计频数"])


def correlation_matrix(df, columns=None, method="pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns is None:
        columns = [
            c for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
        ]
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关分析至少需要两个数值字段。")
    for column in columns:
        _check_column(df, column)
    numeric = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    return numeric.corr(method=method)
