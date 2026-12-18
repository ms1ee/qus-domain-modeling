"""统计分析、异常值检测与标准化模块。"""
import numpy as np
import pandas as pd

IQR_MULTIPLIER = 1.5
DEFAULT_ZSCORE_THRESHOLD = 3.0
DISTRIBUTION_METHODS = [
    ("equal_width", "等宽分箱"),
    ("equal_frequency", "等频分箱"),
]
CORRELATION_METHODS = [
    ("pearson", "Pearson 相关系数"),
    ("spearman", "Spearman 秩相关系数"),
]
OUTLIER_METHODS = [
    ("iqr", "IQR 四分位距法"),
    ("zscore", "Z-score 法"),
]
OUTLIER_HANDLING_MODES = [
    ("mark", "标记异常值（新增标记列）"),
    ("remove", "删除异常记录"),
    ("replace_missing", "替换为缺失值"),
    ("replace_bound", "截断替换为边界值"),
]


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _numeric_series(df, column):
    _check_column(df, column)
    return pd.to_numeric(df[column], errors="coerce").astype(float)


def iqr_bounds(series):
    """返回 (Q1, Q3, 下界, 上界)。"""
    values = pd.Series(series).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法计算四分位数。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def detect_outliers_iqr(df, column):
    """IQR 算法识别数值字段异常值，返回异常记录行（DataFrame）。"""
    numeric = _numeric_series(df, column)
    if numeric.dropna().empty:
        return df.iloc[0:0].copy()
    _, _, lower, upper = iqr_bounds(numeric)
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).to_numpy(dtype=bool)
    return df.loc[mask].copy()


def zscore_series(series):
    """Z-score 标准化（总体标准差）。标准差为 0 时结果均为 0。"""
    numeric = pd.Series(series, dtype=float)
    mean = numeric.mean()
    std = numeric.std(ddof=0)
    if not np.isfinite(std) or std == 0:
        return pd.Series(np.where(numeric.notna(), 0.0, np.nan), index=numeric.index)
    return (numeric - mean) / std


def outlier_bounds(series, method="iqr", threshold=DEFAULT_ZSCORE_THRESHOLD):
    """返回异常值判定的 (下界, 上界)。"""
    numeric = pd.Series(series, dtype=float).dropna()
    if method == "iqr":
        _, _, lower, upper = iqr_bounds(numeric)
        return lower, upper
    if method == "zscore":
        mean = numeric.mean()
        std = numeric.std(ddof=0)
        return mean - threshold * std, mean + threshold * std
    raise ValueError(f"不支持的异常值检测方法：{method}")


def outlier_mask(df, column, method="iqr", threshold=DEFAULT_ZSCORE_THRESHOLD):
    """返回异常值布尔序列（与 df 索引对齐）。"""
    if method == "zscore" and threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    numeric = _numeric_series(df, column)
    if numeric.dropna().empty:
        return pd.Series(False, index=df.index)
    if method == "iqr":
        lower, upper = outlier_bounds(numeric, "iqr")
        mask = (numeric < lower) | (numeric > upper)
    elif method == "zscore":
        mask = zscore_series(numeric).abs() > threshold
    else:
        raise ValueError(f"不支持的异常值检测方法：{method}")
    return mask.fillna(False).astype(bool)


def zscore_normalize(df, column):
    """新增 Z-score 标准化列（列名：字段_Z分数），返回新 DataFrame。"""
    numeric = _numeric_series(df, column)
    result = df.copy()
    result[f"{column}_Z分数"] = zscore_series(numeric).to_numpy()
    return result


def handle_outliers(df, column, method="iqr", handling="mark", threshold=DEFAULT_ZSCORE_THRESHOLD):
    """异常值处理。返回 (处理后的 DataFrame, 异常值数量)。

    handling：
      mark            新增「字段_异常标记」列（是/否）
      remove          删除异常记录
      replace_missing 将异常值替换为缺失值
      replace_bound   将异常值截断为边界值
    """
    mask = outlier_mask(df, column, method, threshold)
    mask_arr = mask.to_numpy(dtype=bool)
    count = int(mask_arr.sum())
    result = df.copy()
    if handling == "mark":
        result[f"{column}_异常标记"] = np.where(mask_arr, "是", "否")
    elif handling == "remove":
        result = result.loc[~mask_arr].reset_index(drop=True)
    elif handling == "replace_missing":
        result.loc[mask_arr, column] = np.nan
    elif handling == "replace_bound":
        numeric = _numeric_series(df, column)
        lower, upper = outlier_bounds(numeric, method, threshold)
        result[column] = numeric.clip(lower, upper).to_numpy()
    else:
        raise ValueError(f"不支持的异常值处理方式：{handling}")
    return result, count


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean、median、std（样本标准差）、range、quartiles（{"25%", "75%"}）。
    分类字段返回：
      counts        {取值: 频数}
      frequencies   {取值: 频率（比率，0~1）}
      mode          众数：唯一众数时为该取值；存在并列众数时为取值列表；无有效值时为 None
      unique_count  唯一值数量（不含缺失值）
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            nan = float("nan")
            return {"mean": nan, "median": nan, "std": nan, "range": nan,
                    "quartiles": {"25%": nan, "75%": nan}}
        quartiles = values.quantile([0.25, 0.75])
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": float(quartiles.loc[0.25]), "75%": float(quartiles.loc[0.75])},
        }

    values = series.dropna()
    total = len(values)
    counts = {str(k): int(v) for k, v in values.value_counts().items()}
    frequencies = {k: (v / total) for k, v in counts.items()} if total else {}
    modes = [str(m) for m in values.mode().tolist()]
    if not modes:
        mode_value = None
    elif len(modes) == 1:
        mode_value = modes[0]
    else:
        mode_value = modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """数值字段频数分布表（等宽或等频分箱）。"""
    numeric = _numeric_series(df, column).dropna()
    if numeric.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "equal_width":
        categories = pd.cut(numeric, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(numeric, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方法：{method}")
    counts = categories.value_counts(sort=False)
    total = len(numeric)
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": count / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率"])


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    data = pd.DataFrame({c: _numeric_series(df, c) for c in columns})
    return data.corr(method=method)
