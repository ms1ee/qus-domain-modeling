"""统计分析模块：异常值检测、标准化、描述性统计、分布与相关分析。"""

import pandas as pd


def _ensure_numeric(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not pd.api.types.is_numeric_dtype(df[column]) or pd.api.types.is_bool_dtype(df[column]):
        raise ValueError(f"字段『{column}』不是数值字段。")


def iqr_bounds(series):
    """计算 IQR 边界，返回 (q1, q3, 下界, 上界)，边界系数为 1.5。"""
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别异常值，返回异常值所在的行（DataFrame）。"""
    _ensure_numeric(df, column)
    series = df[column]
    _, _, lower, upper = iqr_bounds(series.dropna())
    mask = (series < lower) | (series > upper)
    return df[mask].copy()


def mark_outliers_iqr(df, column, flag_column=None):
    """新增布尔列标记异常值（True 表示异常），返回新 DataFrame。"""
    _ensure_numeric(df, column)
    result = df.copy()
    flag = flag_column or f"{column}_异常标记"
    _, _, lower, upper = iqr_bounds(result[column].dropna())
    result[flag] = (result[column] < lower) | (result[column] > upper)
    return result


def replace_outliers(df, column, strategy="median"):
    """替换异常值。strategy: 'median'（中位数替换）/ 'bound'（截断至边界）/ 'nan'（置为缺失）。"""
    _ensure_numeric(df, column)
    if strategy not in ("median", "bound", "nan"):
        raise ValueError("替换策略只能为 'median'、'bound' 或 'nan'。")
    result = df.copy()
    series = result[column].astype(float)
    q1, q3, lower, upper = iqr_bounds(series.dropna())
    mask = (series < lower) | (series > upper)
    if strategy == "median":
        result.loc[mask, column] = series.median()
    elif strategy == "bound":
        result[column] = series.clip(lower=lower, upper=upper)
    else:
        result.loc[mask, column] = float("nan")
    return result


def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化：(x - 均值) / 标准差，结果存入新列，返回新 DataFrame。"""
    _ensure_numeric(df, column)
    result = df.copy()
    series = result[column].astype(float)
    mean = series.mean()
    std = series.std()
    target = new_column or f"{column}_zscore"
    if pd.isna(std) or std == 0:
        result[target] = 0.0
    else:
        result[target] = (series - mean) / std
    return result


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean, median, std, range, quartiles({"25%", "75%"})
    分类字段返回：counts, frequencies, mode, unique_count
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]

    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        clean = series.dropna()
        if clean.empty:
            return {
                "mean": None,
                "median": None,
                "std": None,
                "range": None,
                "quartiles": {"25%": None, "75%": None},
            }
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std()) if len(clean) > 1 else 0.0,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }

    counts_series = series.value_counts(dropna=True)
    total = int(counts_series.sum())
    counts = {k: int(v) for k, v in counts_series.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    modes = series.mode(dropna=True)
    mode = modes.iloc[0] if not modes.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(series.nunique(dropna=True)),
    }


def frequency_distribution(series, bins=10, method="width"):
    """数值字段频数分布表。method: 'width'（等宽分箱）/ 'frequency'（等频分箱）。"""
    if not pd.api.types.is_numeric_dtype(series):
        raise ValueError("频数分布仅适用于数值字段。")
    if int(bins) < 2:
        raise ValueError("分箱数不能小于 2。")
    clean = series.dropna()
    if clean.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "width":
        categories = pd.cut(clean, bins=int(bins), include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(clean, q=int(bins), duplicates="drop")
    else:
        raise ValueError("分箱方式只能为 'width' 或 'frequency'。")

    counts = categories.value_counts(sort=False)
    intervals = list(counts.index)
    total = int(counts.sum())
    cumulative = 0
    rows = []
    for interval, count in zip(intervals, counts.values):
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "下限": float(interval.left),
            "上限": float(interval.right),
            "频数": int(count),
            "频率": (int(count) / total if total else 0.0),
            "累计频数": cumulative,
        })
    return pd.DataFrame(rows, columns=["区间", "下限", "上限", "频数", "频率", "累计频数"])


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵。method: 'pearson' 或 'spearman'。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能为 'pearson' 或 'spearman'。")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    for col in columns:
        _ensure_numeric(df, col)
    return df[list(columns)].corr(method=method)
