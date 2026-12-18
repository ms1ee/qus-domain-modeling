"""统计分析与异常值检测。"""
import numpy as np
import pandas as pd


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _check_numeric(df, column):
    _check_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段。")


# ---------------------------------------------------------------- 异常值

def iqr_bounds(series):
    """返回 IQR 方法的 (下界, 上界)。"""
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def zscore_series(series):
    """计算样本 Z-score（标准差为 0 时全部返回 0）。"""
    std = series.std(ddof=1)
    mean = series.mean()
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=series.index)
    return (series - mean) / std


def _bounds(series, method, threshold):
    if method == "iqr":
        return iqr_bounds(series)
    if method == "zscore":
        mean = series.mean()
        std = series.std(ddof=1)
        return mean - threshold * std, mean + threshold * std
    raise ValueError(f"不支持的异常值检测方法：{method}")


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别异常值，返回异常值所在的行。"""
    _check_numeric(df, column)
    lower, upper = iqr_bounds(df[column])
    mask = (df[column] < lower) | (df[column] > upper)
    return df[mask].copy()


def zscore_normalize(df, column, threshold=3.0):
    """Z-score 标准化：新增标准化列与异常标记列（|z| > threshold）。"""
    _check_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    result = df.copy()
    z = zscore_series(df[column].astype(float))
    result[f"{column}_zscore"] = z
    result[f"{column}_zscore_outlier"] = (z.abs() > threshold).astype(bool)
    return result


def handle_outliers(df, column, method="iqr", action="mark", threshold=3.0):
    """异常值处理。

    method: iqr / zscore
    action: mark(新增标记列) / clip(截尾为边界值) / remove(删除记录) / nan(置为空值)
    """
    _check_numeric(df, column)
    if method not in ("iqr", "zscore"):
        raise ValueError(f"不支持的异常值检测方法：{method}")
    if action not in ("mark", "clip", "remove", "nan"):
        raise ValueError(f"不支持的异常值处理方式：{action}")
    series = df[column].astype(float)
    lower, upper = _bounds(series, method, threshold)
    mask = ((series < lower) | (series > upper)).astype(bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_outlier"] = mask
    elif action == "clip":
        result[column] = series.clip(lower, upper)
    elif action == "nan":
        result[column] = series.mask(mask)
    else:
        result = result[~mask].reset_index(drop=True)
    return result


# ---------------------------------------------------------------- 描述性统计

def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回: mean, median, std(样本标准差), range, quartiles({"25%":..,"75%":..})
    分类字段返回: counts({值: 频数}), frequencies({值: 频率比例}),
                  mode(唯一众数时为该值；多个众数时为列表), unique_count
    """
    _check_column(df, column)
    series = df[column].dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")
    if pd.api.types.is_numeric_dtype(df[column]):
        q = series.quantile([0.25, 0.75])
        std = float(series.std(ddof=1)) if len(series) > 1 else float("nan")
        return {
            "mean": float(series.mean()),
            "median": float(series.median()),
            "std": std,
            "range": float(series.max() - series.min()),
            "quartiles": {"25%": float(q.loc[0.25]), "75%": float(q.loc[0.75])},
        }
    total = len(series)
    value_counts = series.value_counts()
    counts = {k: int(v) for k, v in value_counts.items()}
    frequencies = {k: float(v) / total for k, v in value_counts.items()}
    modes = list(series.mode())
    mode = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(series.nunique()),
    }


# ---------------------------------------------------------------- 分布与相关

def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表；method: width(等宽) / frequency(等频)。"""
    _check_numeric(df, column)
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    series = df[column].dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")
    if method == "width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts().sort_index()
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = table["频数"] / len(series)
    table["累计频率"] = table["频率"].cumsum()
    return table


def correlation(df, columns=None, method="pearson"):
    """计算数值字段间的相关系数矩阵（pearson / spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    if columns is None:
        columns = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    for col in columns:
        _check_numeric(df, col)
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    return df[list(columns)].corr(method=method)
