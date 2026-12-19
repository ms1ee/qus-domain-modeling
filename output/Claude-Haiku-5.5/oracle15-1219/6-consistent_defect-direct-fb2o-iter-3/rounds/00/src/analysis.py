"""统计分析：异常值检测与处理、Z-score 标准化、描述性统计、频数分布与相关系数。"""

import pandas as pd

from utils import check_column, is_numeric_series

NUMERICAL_CATEGORY_THRESHOLD = 10


def _require_numeric(df, column):
    check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段“{column}”不是数值型字段。")


def _py(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if hasattr(value, "item") else value


def is_numerical_column(series):
    """数值字段判定：数值型且唯一值个数超过 10 才视为数值（连续）字段；否则为分类字段。"""
    if not is_numeric_series(series):
        return False
    return int(series.nunique(dropna=True)) > NUMERICAL_CATEGORY_THRESHOLD


def iqr_bounds(series):
    """返回 IQR 算法的下界与上界（Q1 - 1.5*IQR, Q3 + 1.5*IQR）。"""
    values = series.dropna()
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def zscore_bounds(series, threshold):
    """返回 Z-score 阈值对应的上下界（均值 ± threshold * 样本标准差）。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = series.dropna()
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0 或样本不足，无法计算 Z-score。")
    return float(mean - threshold * std), float(mean + threshold * std)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别异常值，返回异常值所在的行。"""
    _require_numeric(df, column)
    series = df[column]
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return df.loc[mask].copy()


def detect_outliers_zscore(df, column, threshold=3.0):
    """使用 Z-score 算法识别异常值（|z| > threshold），返回异常值所在的行。"""
    _require_numeric(df, column)
    series = df[column]
    lower, upper = zscore_bounds(series, threshold)
    mask = (series < lower) | (series > upper)
    return df.loc[mask].copy()


def handle_outliers(df, column, detect_method, action, threshold=3.0):
    """异常值处理。

    detect_method: iqr / zscore
    action: mark（新增标记列）/ median（替换为非异常值中位数）/ clip（截断至边界）/ delete（删除记录）
    """
    _require_numeric(df, column)
    series = df[column]
    if detect_method == "iqr":
        lower, upper = iqr_bounds(series)
    elif detect_method == "zscore":
        lower, upper = zscore_bounds(series, threshold)
    else:
        raise ValueError(f"无效的检测方法：{detect_method}")
    mask = (series < lower) | (series > upper)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记({detect_method})"] = mask
        return result
    if action == "delete":
        return result.loc[~mask].reset_index(drop=True)
    if action == "clip":
        result[column] = series.clip(lower, upper)
        return result
    if action == "median":
        normal = series[~mask].dropna()
        if normal.empty:
            raise ValueError("没有非异常值可用于计算中位数。")
        result.loc[mask, column] = float(normal.median())
        return result
    raise ValueError(f"无效的异常值处理方式：{action}")


def add_zscore_column(df, column):
    """Z-score 标准化转换，新增列 “字段_zscore”。"""
    _require_numeric(df, column)
    series = df[column]
    std = series.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0 或样本不足，无法进行 Z-score 标准化。")
    result = df.copy()
    result[f"{column}_zscore"] = (series - series.mean()) / std
    return result


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段（数值型且唯一值 > 10）返回：
      {"mean", "median", "std", "range", "quartiles": {"25%", "75%"}}
    分类字段（其余字段）返回：
      {"counts", "frequencies", "mode", "unique_count"}
    """
    check_column(df, column)
    series = df[column]
    if is_numerical_column(series):
        values = series.dropna().astype(float)
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    non_null = series.dropna()
    total = len(non_null)
    counts_series = non_null.value_counts(sort=True)
    counts = {_py(k): int(v) for k, v in counts_series.items()}
    frequencies = {_py(k): (float(v) / total if total else 0.0) for k, v in counts_series.items()}
    mode = _py(counts_series.index[0]) if len(counts_series) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。method: width（等宽分箱）/ frequency（等频分箱）。"""
    _require_numeric(df, column)
    values = df[column].dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "width":
        categories = pd.cut(values, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"无效的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
            "累计频数": cumulative,
            "累计频率": (cumulative / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间", "频数", "频率", "累计频数", "累计频率"])


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段之间的相关系数矩阵。method: pearson / spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"无效的相关系数方法：{method}")
    if columns is None:
        columns = [c for c in df.columns if is_numeric_series(df[c])]
    for col in columns:
        _require_numeric(df, col)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    return df[columns].corr(method=method)
</replace>
