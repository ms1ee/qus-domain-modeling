"""统计分析：IQR 与 Z-score 异常值检测、描述性统计、频数分布与相关系数。"""
import numpy as np
import pandas as pd

from utils import TYPE_NUMERIC, detect_field_type

DEFAULT_Z_THRESHOLD = 3.0
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_HANDLING_OPTIONS = [
    ("mark", "标记异常值（新增标记列）"),
    ("remove", "删除异常记录"),
    ("replace", "替换为边界值（缩尾）"),
]
OUTLIER_HANDLINGS = tuple(key for key, _ in OUTLIER_HANDLING_OPTIONS)
DISTRIBUTION_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _numeric_series(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    numeric = pd.to_numeric(df[column], errors="coerce").astype(float)
    if numeric.notna().sum() == 0:
        raise ValueError(f"字段「{column}」中没有有效的数值数据。")
    return numeric


def iqr_bounds(numeric):
    """计算 IQR 边界，返回 (下界, 上界, Q1, Q3)，边界为 Q1-1.5IQR 与 Q3+1.5IQR。"""
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3


def zscore_bounds(numeric, threshold=None):
    """根据 Z-score 阈值计算边界：均值 ± 阈值 × 标准差（总体标准差）。"""
    limit = DEFAULT_Z_THRESHOLD if threshold is None else float(threshold)
    if limit <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    mean = float(numeric.mean())
    std = float(numeric.std(ddof=0))
    if std == 0 or pd.isna(std):
        return -np.inf, np.inf
    return mean - limit * std, mean + limit * std


def _bounds(numeric, method, threshold=None):
    if method == "iqr":
        lower, upper, _, _ = iqr_bounds(numeric)
        return lower, upper
    if method == "zscore":
        return zscore_bounds(numeric, threshold)
    raise ValueError(f"不支持的异常值检测方法：{method}")


def outlier_mask(df, column, method="iqr", threshold=None):
    """返回与 df 索引对齐的异常值布尔掩码。"""
    numeric = _numeric_series(df, column)
    lower, upper = _bounds(numeric, method, threshold)
    return ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的记录。"""
    mask = outlier_mask(df, column, "iqr")
    return df.loc[mask].copy()


def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化：新增 (值-均值)/标准差 列，默认列名为「字段_zscore」。"""
    numeric = _numeric_series(df, column)
    mean = float(numeric.mean())
    std = float(numeric.std(ddof=0))
    target = new_column or f"{column}_zscore"
    result = df.copy()
    if std == 0 or pd.isna(std):
        result[target] = 0.0
    else:
        result[target] = (numeric - mean) / std
    return result


def handle_outliers(df, column, method="iqr", handling="mark", threshold=None):
    """异常值处理。

    handling:
      mark    - 新增「字段_是否异常」布尔标记列；
      remove  - 删除异常记录；
      replace - 将异常值替换为边界值（缩尾）。
    """
    if handling not in OUTLIER_HANDLINGS:
        raise ValueError(f"不支持的异常值处理方式：{handling}")
    numeric = _numeric_series(df, column)
    lower, upper = _bounds(numeric, method, threshold)
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    if handling == "mark":
        result = df.copy()
        result[f"{column}_是否异常"] = mask
        return result
    if handling == "remove":
        return df.loc[~mask].copy()
    result = df.copy()
    result[column] = numeric.clip(lower=lower, upper=upper)
    return result


def get_descriptive_stats(df, column):
    """描述性统计。

    数值型字段返回：mean、median、std（样本标准差，n>1）、range、
    quartiles（{"25%": Q1, "75%": Q3}）。
    分类型字段返回：counts（取值->频数）、frequencies（取值->频率，比例形式）、
    mode（众数，存在并列时取排序后的第一个）、unique_count（唯一值个数）。
    缺失值不参与统计。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if detect_field_type(series) == TYPE_NUMERIC:
        numeric = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if numeric.empty:
            return {
                "mean": None,
                "median": None,
                "std": None,
                "range": None,
                "quartiles": {"25%": None, "75%": None},
            }
        std = float(numeric.std(ddof=1)) if len(numeric) > 1 else 0.0
        return {
            "mean": float(numeric.mean()),
            "median": float(numeric.median()),
            "std": std,
            "range": float(numeric.max() - numeric.min()),
            "quartiles": {
                "25%": float(numeric.quantile(0.25)),
                "75%": float(numeric.quantile(0.75)),
            },
        }
    valid = series.dropna().astype(str)
    total = int(valid.size)
    counts = valid.value_counts()
    modes = valid.mode().tolist()
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {
            str(k): (float(v) / total if total else 0.0) for k, v in counts.items()
        },
        "mode": str(modes[0]) if modes else None,
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """数值字段频数分布。method: equal_width（等宽）或 equal_frequency（等频）。"""
    if method not in DISTRIBUTION_METHODS:
        raise ValueError(f"不支持的分箱方法：{method}")
    bins = int(bins)
    if bins < 1:
        raise ValueError("分箱数量必须大于 0。")
    numeric = _numeric_series(df, column).dropna()
    if method == "equal_width":
        categories = pd.cut(numeric, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(numeric, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "下界": float(interval.left),
            "上界": float(interval.right),
            "频数": int(count),
            "频率": (float(count) / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["下界", "上界", "频数", "频率"])


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    columns = list(dict.fromkeys(columns))
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    data = pd.DataFrame(
        {column: _numeric_series(df, column) for column in columns},
        index=df.index,
    )
    return data.corr(method=method)
