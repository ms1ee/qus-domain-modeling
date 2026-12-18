"""统计分析与异常值检测模块：描述性统计、IQR/Z-score异常值检测与处理、频数分布与相关系数。"""

import pandas as pd

IQR_MULTIPLIER = 1.5
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_HANDLING_MODES = ("mark", "delete", "cap", "median")
CORRELATION_METHODS = ("pearson", "spearman")


def _ensure_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _numeric_series(df, column):
    """返回数值型字段（float，保留原索引）；非数值型字段抛出中文错误。"""
    _ensure_column(df, column)
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段“{column}”不是数值型字段。")
    return series.astype(float)


def calculate_iqr_bounds(df, column):
    """计算IQR异常值边界，返回 (下界, 上界)。"""
    valid = _numeric_series(df, column).dropna()
    if valid.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = valid.quantile(0.25)
    q3 = valid.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - IQR_MULTIPLIER * iqr), float(q3 + IQR_MULTIPLIER * iqr)


def detect_outliers_iqr(df, column):
    """使用IQR算法识别数值字段的异常值，返回异常值所在的记录（DataFrame）。"""
    lower, upper = calculate_iqr_bounds(df, column)
    series = _numeric_series(df, column)
    mask = (series < lower) | (series > upper)
    return df.loc[mask].copy()


def zscore_normalize(df, column):
    """Z-score标准化：返回标准化后的 Series（(x - 均值) / 样本标准差）。"""
    series = _numeric_series(df, column)
    valid = series.dropna()
    if len(valid) < 2:
        raise ValueError("有效数据不足两条，无法进行Z-score标准化。")
    mean = valid.mean()
    std = valid.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("该字段标准差为0，无法进行Z-score标准化。")
    z = (series - mean) / std
    z.name = f"{column}_zscore"
    return z


def calculate_zscore_bounds(df, column, threshold):
    """依据Z-score阈值计算边界，返回 (下界, 上界)。"""
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    valid = _numeric_series(df, column).dropna()
    if len(valid) < 2:
        raise ValueError("有效数据不足两条，无法计算Z-score边界。")
    mean = valid.mean()
    std = valid.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("该字段标准差为0，无法进行Z-score检测。")
    return float(mean - threshold * std), float(mean + threshold * std)


def detect_outliers_zscore(df, column, threshold=3.0):
    """使用Z-score阈值识别异常值（|Z| > threshold），返回异常值记录。"""
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    z = zscore_normalize(df, column)
    return df.loc[z.abs() > threshold].copy()


def _outlier_mask(df, column, method, threshold):
    series = _numeric_series(df, column)
    if method == "iqr":
        lower, upper = calculate_iqr_bounds(df, column)
    elif method == "zscore":
        lower, upper = calculate_zscore_bounds(df, column, threshold)
    else:
        raise ValueError("异常值检测方法无效，可选：iqr、zscore。")
    mask = (series < lower) | (series > upper)
    return mask, lower, upper


def handle_outliers(df, column, method="iqr", handling="mark", threshold=3.0):
    """异常值处理。

    method: iqr / zscore；
    handling: mark（新增 {column}_outlier 标记字段）、delete（删除异常记录）、
              cap（截断替换为边界值）、median（替换为非异常值的中位数）。
    返回处理后的 DataFrame（原数据不被修改）。
    """
    if handling not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式无效，可选：mark、delete、cap、median。")
    mask, lower, upper = _outlier_mask(df, column, method, threshold)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_outlier"] = mask.values
    elif handling == "delete":
        result = result.loc[~mask].reset_index(drop=True)
    elif handling == "cap":
        series = _numeric_series(df, column)
        result[column] = series.clip(lower, upper)
    else:
        series = _numeric_series(df, column)
        normal_values = series[~mask].dropna()
        if normal_values.empty:
            raise ValueError("除异常值外没有有效数据，无法计算中位数。")
        median = normal_values.median()
        result[column] = series.where(~mask, median)
    return result


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean、median、std、range、quartiles（{"25%": ..., "75%": ...}）。
    分类字段返回：counts、frequencies（值 -> 频率）、mode、unique_count。
    """
    _ensure_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有有效数值。")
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
    valid = series.dropna()
    total = len(valid)
    value_counts = valid.value_counts()
    counts = {str(k): int(v) for k, v in value_counts.items()}
    frequencies = {str(k): (int(v) / total if total else 0.0) for k, v in value_counts.items()}
    modes = valid.mode()
    mode = str(modes.iloc[0]) if not modes.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """数值字段频数分布。method: equal_width（等宽分箱）或 equal_frequency（等频分箱）。

    返回列：lower_bound、upper_bound、count、frequency（频率）。
    """
    if not isinstance(bins, int) or isinstance(bins, bool) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    valid = _numeric_series(df, column).dropna()
    if valid.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "equal_width":
        categories = pd.cut(valid, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(valid, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法无效，可选：equal_width、equal_frequency。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "count": int(count),
            "frequency": (int(count) / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "count", "frequency"])


def correlation(df, column1, column2, method="pearson"):
    """计算两个数值字段的相关系数（pearson 或 spearman），返回 float。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选：pearson、spearman。")
    if column1 == column2:
        raise ValueError("请选择两个不同的字段计算相关系数。")
    pair = pd.DataFrame({
        "a": _numeric_series(df, column1),
        "b": _numeric_series(df, column2),
    }).dropna()
    if len(pair) < 2:
        raise ValueError("有效成对数据不足两条，无法计算相关系数。")
    value = pair["a"].corr(pair["b"], method=method)
    if pd.isna(value):
        raise ValueError("字段方差为0，无法计算相关系数。")
    return float(value)


def correlation_matrix(df, method="pearson"):
    """计算全部数值字段之间的相关系数矩阵（DataFrame）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选：pearson、spearman。")
    numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("数值型字段不足两个，无法计算相关矩阵。")
    return numeric.corr(method=method)
