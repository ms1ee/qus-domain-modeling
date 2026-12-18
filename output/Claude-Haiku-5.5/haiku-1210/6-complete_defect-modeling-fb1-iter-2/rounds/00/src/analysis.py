"""统计分析：IQR 异常值检测、描述性统计、频数分布与相关系数。"""
import pandas as pd


def _ensure_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _require_numeric(series, column):
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段 {column} 不是数值类型")


def iqr_bounds(series):
    """计算 IQR 统计量，返回 (Q1, Q3, 下边界, 上边界)。"""
    valid = series.dropna().astype(float)
    if valid.empty:
        raise ValueError("该字段没有有效数据")
    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    _ensure_column(df, column)
    _require_numeric(df[column], column)
    _, _, lower, upper = iqr_bounds(df[column])
    mask = (df[column] < lower) | (df[column] > upper)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """描述性统计。
    数值字段返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类字段返回: counts, frequencies, mode, unique_count
    """
    _ensure_column(df, column)
    series = df[column]
    valid = series.dropna()
    if valid.empty:
        raise ValueError(f"字段 {column} 没有有效数据")

    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        std = valid.std()
        return {
            "mean": float(valid.mean()),
            "median": float(valid.median()),
            "std": float(std) if pd.notna(std) else 0.0,
            "range": float(valid.max() - valid.min()),
            "quartiles": {
                "25%": float(valid.quantile(0.25)),
                "75%": float(valid.quantile(0.75)),
            },
        }

    counts = valid.value_counts()
    total = int(counts.sum())
    frequencies = {value: float(count) / total for value, count in counts.items()}
    modes = valid.mode()
    mode_value = modes.iloc[0] if not modes.empty else None
    return {
        "counts": {value: int(count) for value, count in counts.items()},
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, method="equal_width", bin_count=10):
    """数值字段频数分布表，method 为 equal_width（等宽）或 equal_frequency（等频）。"""
    _ensure_column(df, column)
    _require_numeric(df[column], column)
    if bin_count < 2:
        raise ValueError("分箱数量至少为 2")
    valid = df[column].dropna().astype(float)
    if valid.empty:
        raise ValueError("该字段没有有效数据")
    if method == "equal_width":
        binned = pd.cut(valid, bins=bin_count, include_lowest=True)
    elif method == "equal_frequency":
        binned = pd.qcut(valid, q=bin_count, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = binned.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, frequency in counts.items():
        rows.append({
            "区间下界": float(interval.left),
            "区间上界": float(interval.right),
            "频数": int(frequency),
            "频率": round(float(frequency) / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间下界", "区间上界", "频数", "频率"])


def correlation_between(df, column_a, column_b, method="pearson"):
    """计算两个数值字段之间的相关系数（pearson 或 spearman）。"""
    for column in (column_a, column_b):
        _ensure_column(df, column)
    pair = df[[column_a, column_b]].apply(pd.to_numeric, errors="coerce").dropna()
    if len(pair) < 2:
        raise ValueError("有效样本不足，无法计算相关系数")
    value = pair[column_a].corr(pair[column_b], method=method)
    if pd.isna(value):
        raise ValueError("无法计算相关系数（字段为常数）")
    return float(value)


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵。"""
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段")
    for column in columns:
        _ensure_column(df, column)
        _require_numeric(df[column], column)
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    return df[columns].astype(float).corr(method=method)
