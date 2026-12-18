"""统计分析与异常值检测模块：IQR、Z-score、描述性统计、频数分布与相关系数。"""
import pandas as pd

OUTLIER_METHODS = ("iqr", "zscore")
REPLACE_STRATEGIES = ("bound", "median", "nan")
CORRELATION_METHODS = ("pearson", "spearman")
DISTRIBUTION_METHODS = ("width", "frequency")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")


def _to_python(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if hasattr(value, "item") else value


def get_numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """获取数值序列；非数值字段若可转换则转换，否则报错。"""
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return series
    converted = pd.to_numeric(series, errors="coerce")
    if converted.notna().sum() < series.notna().sum():
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return converted


def iqr_bounds(series: pd.Series):
    """返回 IQR 法的 (下界, 上界)，下界 = Q1 - 1.5*IQR，上界 = Q3 + 1.5*IQR。"""
    clean = series.dropna()
    if clean.empty:
        raise ValueError("字段无有效数值数据。")
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def zscore_bounds(series: pd.Series, threshold: float = 3.0):
    """返回 Z-score 法的 (下界, 上界)，即 mean ± threshold * std（样本标准差）。"""
    clean = series.dropna()
    if len(clean) < 2:
        raise ValueError("有效数据不足，无法计算 Z-score。")
    mean = float(clean.mean())
    std = float(clean.std(ddof=1))
    if std == 0 or pd.isna(std):
        raise ValueError("字段标准差为 0，无法进行 Z-score 计算。")
    return mean - threshold * std, mean + threshold * std


def outlier_mask(series: pd.Series, method: str = "iqr", threshold: float = 3.0):
    """返回 (异常值布尔掩码, 下界, 上界)。"""
    if method == "iqr":
        lower, upper = iqr_bounds(series)
    elif method == "zscore":
        lower, upper = zscore_bounds(series, threshold)
    else:
        raise ValueError("异常值检测方法必须为 'iqr' 或 'zscore'。")
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return mask, lower, upper


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    series = get_numeric_series(df, column)
    mask, _, _ = outlier_mask(series, "iqr")
    return df[mask].copy()


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """使用 Z-score 阈值识别异常值，返回异常值所在的行。"""
    series = get_numeric_series(df, column)
    mask, _, _ = outlier_mask(series, "zscore", threshold)
    return df[mask].copy()


def zscore_normalize(df: pd.DataFrame, column: str, new_column=None) -> pd.DataFrame:
    """Z-score 标准化：(x - mean) / std，结果写入新列。"""
    series = get_numeric_series(df, column)
    clean = series.dropna()
    if len(clean) < 2:
        raise ValueError("有效数据不足，无法进行 Z-score 标准化。")
    mean = float(clean.mean())
    std = float(clean.std(ddof=1))
    if std == 0 or pd.isna(std):
        raise ValueError("字段标准差为 0，无法进行 Z-score 标准化。")
    result = df.copy()
    result[new_column or f"{column}_zscore"] = (series - mean) / std
    return result


def _outlier_context(df, column, method, threshold):
    series = get_numeric_series(df, column)
    mask, lower, upper = outlier_mask(series, method, threshold)
    return series, mask, lower, upper


def mark_outliers(df, column, method="iqr", threshold=3.0, flag_column=None):
    """在新列中标记异常值（True/False），返回 (结果 DataFrame, 异常值数量)。"""
    _, mask, _, _ = _outlier_context(df, column, method, threshold)
    result = df.copy()
    result[flag_column or f"{column}_异常标记"] = mask.values
    return result, int(mask.sum())


def replace_outliers(df, column, method="iqr", strategy="bound", threshold=3.0):
    """处理异常值，返回 (结果 DataFrame, 异常值数量)。

    strategy: bound 缩尾至边界值；median 替换为中位数；nan 替换为空值。
    """
    if strategy not in REPLACE_STRATEGIES:
        raise ValueError("处理策略必须为 'bound'、'median' 或 'nan'。")
    series, mask, lower, upper = _outlier_context(df, column, method, threshold)
    if strategy == "bound":
        new_series = series.clip(lower=lower, upper=upper)
    elif strategy == "median":
        new_series = series.mask(mask, float(series.dropna().median()))
    else:
        new_series = series.mask(mask)
    result = df.copy()
    result[column] = new_series
    return result, int(mask.sum())


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean, median, std, range, quartiles({"25%", "75%"})；
    分类字段返回：
      counts: {值: 频数}
      frequencies: {值: 频率}，频率为 0-1 之间的比例（频数 / 有效记录数）
      mode: 出现频率最高的值（若并列，取在数据中最先出现者）
      unique_count: 唯一值数量（不含空值）
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        clean = series.dropna().astype(float)
        if clean.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
        std = float(clean.std(ddof=1)) if len(clean) > 1 else 0.0
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": std,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }

    values = series.dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")
    counts = values.value_counts(sort=False)
    total = int(counts.sum())
    max_count = int(counts.max())
    # 众数：在最大频数的候选值中，取数据中最先出现的值
    mode_value = None
    for candidate in values.drop_duplicates():
        if int(counts[candidate]) == max_count:
            mode_value = candidate
            break

    count_dict = {}
    frequency_dict = {}
    for key, count in counts.items():
        py_key = _to_python(key)
        count_dict[py_key] = int(count)
        frequency_dict[py_key] = int(count) / total

    return {
        "counts": count_dict,
        "frequencies": frequency_dict,
        "mode": _to_python(mode_value),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表，method: width 等宽分箱 / frequency 等频分箱。"""
    if method not in DISTRIBUTION_METHODS:
        raise ValueError("分箱方式必须为 'width' 或 'frequency'。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数量必须为不小于 2 的整数。")
    series = get_numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if method == "width":
        categories = pd.cut(series, bins=bins)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "interval": [str(interval) for interval in counts.index],
        "count": counts.values.astype(int),
    })
    table["ratio"] = (table["count"] / max(total, 1) * 100).round(2)
    table["cumulative_count"] = table["count"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 'pearson' 或 'spearman'。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    data = pd.DataFrame({col: get_numeric_series(df, col) for col in columns})
    return data.corr(method=method).round(4)
