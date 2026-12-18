"""统计分析模块：描述性统计、频数分布、相关系数、IQR 与 Z-score 异常检测。"""
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

IQR_FACTOR = 1.5


def _check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("参数 df 必须为 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def is_numeric_column(df, column):
    """判断字段是否为数值字段（布尔字段不视为数值）。"""
    series = df[column]
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def _require_numeric(df, column):
    _check_column(df, column)
    if not is_numeric_column(df, column):
        raise ValueError(f"字段“{column}”不是数值字段。")


def iqr_bounds(series):
    """计算 IQR 异常边界，返回 (下界, 上界, Q1, Q3)。"""
    valid = pd.to_numeric(series, errors="coerce").dropna()
    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_FACTOR * iqr, q3 + IQR_FACTOR * iqr, q1, q3


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常记录所在的行。"""
    _require_numeric(df, column)
    series = df[column]
    low, high, _, _ = iqr_bounds(series)
    mask = (series < low) | (series > high)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """描述性统计。
    数值字段返回 mean / median / std(样本标准差) / range / quartiles；
    分类字段返回 counts / frequencies / mode / unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_column(df, column):
        valid = series.dropna().astype(float)
        if valid.empty:
            raise ValueError(f"字段“{column}”没有有效数值。")
        std = float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
        return {
            "mean": float(valid.mean()),
            "median": float(valid.median()),
            "std": std,
            "range": float(valid.max() - valid.min()),
            "quartiles": {
                "25%": float(valid.quantile(0.25)),
                "75%": float(valid.quantile(0.75)),
            },
        }
    valid = series.dropna().astype(str)
    total = len(valid)
    if total == 0:
        return {"counts": {}, "frequencies": {}, "mode": [], "unique_count": 0}
    counts = valid.value_counts()
    max_count = counts.max()
    modes = [str(k) for k in counts[counts == max_count].index]
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": modes,
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。method: width（等宽分箱）或 frequency（等频分箱）。"""
    _require_numeric(df, column)
    if bins < 2:
        raise ValueError("分箱数量至少为 2。")
    valid = df[column].dropna().astype(float)
    if valid.empty:
        raise ValueError(f"字段“{column}”没有有效数值。")
    if method == "width":
        categories = pd.cut(valid, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(valid, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法必须为 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total if total else 0.0,
    })
    result["累计频数"] = result["频数"].cumsum()
    result["累计频率"] = result["累计频数"] / total if total else 0.0
    return result


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if columns is None:
        cols = [c for c in df.columns if is_numeric_column(df, c)]
    else:
        cols = list(columns)
        for c in cols:
            _require_numeric(df, c)
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return df[cols].astype(float).corr(method=method)


def zscore_normalize(df, column, threshold=3.0):
    """Z-score 标准化：新增 Z 分数列与异常标记列（|Z| > threshold 视为异常）。"""
    _require_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    series = df[column].astype(float)
    std = series.std(ddof=1)
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=series.index)
    else:
        z = (series - series.mean()) / std
    z = z.where(series.notna())
    result = df.copy()
    result[f"{column}_Z分数"] = z
    result[f"{column}_Z异常"] = z.abs() > threshold
    return result
