"""统计分析与异常值检测模块：IQR/Z-score 异常值、描述性统计、频数分布、相关系数。"""
import numpy as np
import pandas as pd

NEG_INF = float("-inf")
POS_INF = float("inf")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "clip", "nan", "remove")
BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _numeric_series(df, column):
    _check_column(df, column)
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段“{column}”不是数值字段。")
    return series.astype(float)


def _outlier_bounds(series, method, multiplier=1.5, z_threshold=3.0):
    """计算异常值判定的上下界。"""
    clean = series.dropna()
    if method == "iqr":
        if clean.empty:
            return NEG_INF, POS_INF
        q1 = clean.quantile(0.25)
        q3 = clean.quantile(0.75)
        iqr = q3 - q1
        return float(q1 - multiplier * iqr), float(q3 + multiplier * iqr)
    if method == "zscore":
        if clean.size < 2:
            return NEG_INF, POS_INF
        std = clean.std(ddof=1)
        if pd.isna(std) or std == 0:
            return NEG_INF, POS_INF
        mean = clean.mean()
        return float(mean - z_threshold * std), float(mean + z_threshold * std)
    raise ValueError(f"不支持的异常值检测方法：{method}")


def _outlier_mask(series, method, multiplier=1.5, z_threshold=3.0):
    lower, upper = _outlier_bounds(series, method, multiplier, z_threshold)
    mask = (series < lower) | (series > upper)
    return mask.fillna(False).astype(bool), lower, upper


def iqr_bounds(series, multiplier=1.5):
    """IQR 上下界：[Q1 - k*IQR, Q3 + k*IQR]。"""
    return _outlier_bounds(series.astype(float), "iqr", multiplier)


def detect_outliers_iqr(df, column, multiplier=1.5):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    series = _numeric_series(df, column)
    mask, _, _ = _outlier_mask(series, "iqr", multiplier)
    return df.loc[mask]


def detect_outliers_zscore(df, column, threshold=3.0):
    """使用 Z-score 阈值识别异常值，返回异常值所在的行。"""
    series = _numeric_series(df, column)
    mask, _, _ = _outlier_mask(series, "zscore", z_threshold=threshold)
    return df.loc[mask]


def zscore_normalize(df, column):
    """Z-score 标准化：(x - 均值) / 样本标准差，返回 Series。"""
    series = _numeric_series(df, column)
    std = series.std(ddof=1)
    mean = series.mean()
    if pd.isna(std) or std == 0:
        result = pd.Series(np.where(series.isna(), np.nan, 0.0), index=series.index)
    else:
        result = (series - mean) / std
    result.name = f"{column}_zscore"
    return result


def handle_outliers(df, column, method="iqr", action="mark",
                    iqr_multiplier=1.5, z_threshold=3.0):
    """异常值处理。

    action: mark（新增 <字段>_outlier 标记列）、clip（截断为边界值）、
            nan（替换为空值）、remove（删除异常记录）。
    """
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值检测方法：{method}")
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    series = _numeric_series(df, column)
    mask, lower, upper = _outlier_mask(series, method, iqr_multiplier, z_threshold)
    result = df.copy()
    if action == "mark":
        result[f"{column}_outlier"] = mask.values
    elif action == "clip":
        result[column] = series.clip(lower, upper)
    elif action == "nan":
        result.loc[mask, column] = np.nan
    else:
        result = result.loc[~mask].reset_index(drop=True)
    return result


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean, median, std（样本标准差）, range, quartiles（{"25%", "75%"}）
    分类字段返回：counts（{值: 频数}）, frequencies（{值: 频率(小数)}）,
                  mode（唯一众数时为该值本身；存在并列众数时为众数列表）,
                  unique_count（唯一值数量）
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            nan = float("nan")
            return {"mean": nan, "median": nan, "std": nan, "range": nan,
                    "quartiles": {"25%": nan, "75%": nan}}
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

    texts = series.dropna().astype(str)
    total = len(texts)
    counts = texts.value_counts()
    counts_dict = {str(k): int(v) for k, v in counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    if counts.empty:
        mode = []
    else:
        top = counts.max()
        modes = [str(k) for k, v in counts.items() if v == top]
        mode = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(texts.nunique()),
    }


def frequency_distribution(df, column, method="equal_width", bin_count=10):
    """数值字段频数分布表（等宽或等频分箱）。"""
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if bin_count < 1:
        raise ValueError("分箱数必须为正整数。")
    series = _numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError("该字段没有有效的数值数据。")
    if method == "equal_width":
        binned = pd.cut(series, bins=bin_count, include_lowest=True)
    else:
        binned = pd.qcut(series, q=bin_count, duplicates="drop")
    counts = binned.value_counts(sort=False)
    total = len(series)
    rows = [{
        "lower_bound": float(interval.left),
        "upper_bound": float(interval.right),
        "count": int(count),
        "frequency_rate": round(count / total, 4),
    } for interval, count in counts.items()]
    return pd.DataFrame(rows)


def correlation_matrix(df, columns, method="pearson"):
    """数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要选择两个数值字段。")
    sub = pd.DataFrame({c: _numeric_series(df, c) for c in columns})
    return sub.corr(method=method)
