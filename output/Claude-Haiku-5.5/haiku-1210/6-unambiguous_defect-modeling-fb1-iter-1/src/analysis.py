"""统计分析模块：描述性统计、IQR异常值检测、Z-score、频数分布与相关性分析。"""
import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def is_numeric_column(series):
    """数值型字段判断（布尔型不视为数值型）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _require_numeric(df, column):
    _check_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段“{column}”不是数值型字段，无法执行该分析。")


def compute_iqr_bounds(series, k=1.5):
    """计算 IQR 边界，返回 (下界, 上界, Q1, Q3)。"""
    values = series.dropna().astype(float)
    if values.empty:
        raise ValueError("字段没有有效数值，无法计算四分位数。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr, q1, q3


def iqr_outlier_mask(df, column, k=1.5):
    """返回布尔序列：True 表示该记录为 IQR 异常值。"""
    _require_numeric(df, column)
    lower, upper, _, _ = compute_iqr_bounds(df[column], k)
    values = df[column].astype(float)
    return ((values < lower) | (values > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在记录。"""
    mask = iqr_outlier_mask(df, column)
    return df[mask].copy()


def zscore_normalize(df, column, threshold=3.0):
    """Z-score 标准化：新增标准化列与异常标记列（|z| > threshold 视为异常）。"""
    _require_numeric(df, column)
    values = df[column].astype(float)
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或样本不足，无法进行Z-score标准化。")
    result = df.copy()
    z_column = f"{column}_zscore"
    result[z_column] = (values - mean) / std
    result[f"{column}_zscore_outlier"] = result[z_column].abs() > threshold
    return result


def get_descriptive_stats(df, column):
    """描述性统计。

    数值型返回: mean, median, std(样本标准差), range, quartiles({"25%", "75%"})
    分类型返回: counts({值: 频数}), frequencies({值: 频率(比例)}),
                mode(众数字符串，多个众数以“, ”连接), unique_count
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("字段没有有效数值，无法计算描述性统计。")
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }
    values = series.dropna().astype(str)
    if values.empty:
        raise ValueError("字段没有有效数据，无法计算描述性统计。")
    counts = values.value_counts()
    total = int(counts.sum())
    max_count = counts.max()
    modes = [str(v) for v in counts[counts == max_count].index.tolist()]
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": ", ".join(modes),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """数值字段频数分布表（等宽或等频分箱）。返回 DataFrame。"""
    _require_numeric(df, column)
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方法: {method}")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("字段没有有效数值，无法生成频数分布。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = len(values)
    rows = [
        {
            "lower": float(interval.left),
            "upper": float(interval.right),
            "frequency": int(count),
            "frequency_rate": float(count) / total,
        }
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["lower", "upper", "frequency", "frequency_rate"])


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要选择2个数值字段。")
    for column in columns:
        _require_numeric(df, column)
    return df[columns].astype(float).corr(method=method)


def correlation_between(df, column_a, column_b, method="pearson"):
    """计算两个数值字段之间的相关系数（返回 float）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    _require_numeric(df, column_a)
    _require_numeric(df, column_b)
    pair = df[[column_a, column_b]].dropna().astype(float)
    if len(pair) < 3:
        raise ValueError("有效样本不足3条，无法计算相关系数。")
    return float(pair[column_a].corr(pair[column_b], method=method))
