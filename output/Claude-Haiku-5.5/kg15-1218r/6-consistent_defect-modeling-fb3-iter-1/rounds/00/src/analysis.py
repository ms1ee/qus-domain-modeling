"""统计分析、异常值检测与分布分析模块。"""
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

CATEGORICAL_THRESHOLD = 10
IQR_MULTIPLIER = 1.5


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def _to_py(value):
    return value.item() if hasattr(value, "item") else value


def is_numerical_column(df: pd.DataFrame, column: str) -> bool:
    """数值字段且去重值数量多于 10 个时视为数值型字段，否则为分类字段。"""
    series = df[column]
    return (is_numeric_dtype(series) and not is_bool_dtype(series)
            and series.nunique(dropna=True) > CATEGORICAL_THRESHOLD)


def compute_iqr_bounds(df: pd.DataFrame, column: str) -> dict:
    series = _numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError("该字段没有有效数值，无法计算四分位数。")
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return {
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower": q1 - IQR_MULTIPLIER * iqr,
        "upper": q3 + IQR_MULTIPLIER * iqr,
    }


def mark_outliers_iqr(df: pd.DataFrame, column: str) -> pd.Series:
    """返回 IQR 方法的异常标记（布尔序列）。"""
    bounds = compute_iqr_bounds(df, column)
    series = _numeric_series(df, column)
    mask = (series < bounds["lower"]) | (series > bounds["upper"])
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常记录行。"""
    mask = mark_outliers_iqr(df, column)
    return df.loc[mask].copy()


def zscore_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score 标准化序列。标准差为 0 时返回全 0。"""
    series = _numeric_series(df, column)
    mean = series.mean()
    std = series.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=df.index)
    return (series - mean) / std


def zscore_outlier_mask(df: pd.DataFrame, column: str, threshold: float) -> pd.Series:
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为正数。")
    z_values = zscore_series(df, column)
    return (z_values.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_zscore(df, column, threshold) -> pd.DataFrame:
    """使用 Z-score 方法识别异常值，返回异常记录行。"""
    mask = zscore_outlier_mask(df, column, threshold)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column) -> dict:
    """数值字段返回均值、中位数、标准差、极差、四分位数；分类字段返回频数、频率、众数、唯一值数量。"""
    _check_column(df, column)
    if is_numerical_column(df, column):
        series = _numeric_series(df, column).dropna()
        if series.empty:
            raise ValueError("该字段没有有效数值，无法统计。")
        std = float(series.std(ddof=1)) if len(series) > 1 else 0.0
        return {
            "mean": float(series.mean()),
            "median": float(series.median()),
            "std": std,
            "range": float(series.max() - series.min()),
            "quartiles": {
                "25%": float(series.quantile(0.25)),
                "75%": float(series.quantile(0.75)),
            },
        }

    series = df[column].dropna()
    counts = series.value_counts()
    total = int(counts.sum())
    counts_dict = {_to_py(key): int(value) for key, value in counts.items()}
    frequencies = {key: (value / total if total else 0.0) for key, value in counts_dict.items()}
    mode = _to_py(counts.index[0]) if not counts.empty else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts_dict),
    }


def frequency_distribution(df, column, method, bin_count) -> pd.DataFrame:
    """数值字段频数分布表，method 可为 equal_width（等宽）或 equal_frequency（等频）。"""
    if method not in ("equal_width", "equal_frequency"):
        raise ValueError("分箱方式必须为等宽或等频。")
    if not isinstance(bin_count, int) or bin_count < 1:
        raise ValueError("分箱数量必须为不小于 1 的整数。")
    series = _numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "equal_width":
        categories = pd.cut(series, bins=bin_count, include_lowest=True)
    else:
        categories = pd.qcut(series, q=bin_count, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = [
        {
            "区间下界": float(interval.left),
            "区间上界": float(interval.right),
            "频数": int(count),
            "频率": (count / total) if total else 0.0,
        }
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["区间下界", "区间上界", "频数", "频率"])


def correlation_analysis(df, columns, method="pearson") -> pd.DataFrame:
    """计算字段间相关系数矩阵，method 可为 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 Pearson 或 Spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要选择两个字段。")
    data = pd.DataFrame({column: _numeric_series(df, column) for column in columns})
    return data.corr(method=method)
