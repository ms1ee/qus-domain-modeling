"""异常值检测（IQR / Z-score）、描述性统计、频数分布与相关分析。"""

import pandas as pd

from data_io import NUMERICAL, infer_field_type

IQR_MULTIPLIER = 1.5
CORRELATION_METHODS = ("pearson", "spearman")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_HANDLING_MODES = ("mark", "replace", "delete")
BINNING_METHODS = ("width", "frequency")
MARK_COLUMN_SUFFIX = "_异常标记"


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError("字段“%s”不存在" % column)


def _numeric(df, column):
    _require_column(df, column)
    if infer_field_type(df[column]) != NUMERICAL:
        raise ValueError("字段“%s”不是数值型字段" % column)
    return pd.to_numeric(df[column], errors="coerce")


def validate_threshold(threshold):
    """校验 Z-score 阈值必须为大于 0 的有限数字。"""
    if threshold is None:
        raise ValueError("请指定 Z-score 阈值")
    try:
        value = float(threshold)
    except (TypeError, ValueError):
        raise ValueError("阈值必须为数字")
    if value != value or value <= 0:
        raise ValueError("阈值必须大于 0")
    return value


# ---------------------------------------------------------------- 异常值

def iqr_bounds(df, column):
    """计算 IQR 异常值判定的下界与上界。"""
    values = _numeric(df, column).dropna()
    if values.empty:
        raise ValueError("字段“%s”没有有效数值" % column)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def _iqr_mask(df, column):
    values = _numeric(df, column)
    lower, upper = iqr_bounds(df, column)
    return ((values < lower) | (values > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的记录。"""
    mask = _iqr_mask(df, column)
    return df[mask].copy()


def zscore_normalize(df, column):
    """Z-score 标准化，返回标准化后的 Series。"""
    values = _numeric(df, column)
    mean = values.mean()
    std = values.std()
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=df.index)
    return (values - mean) / std


def _zscore_mask(df, column, threshold):
    z = zscore_normalize(df, column)
    return (z.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_zscore(df, column, threshold):
    """使用 Z-score 阈值识别异常值，返回异常记录。"""
    threshold = validate_threshold(threshold)
    return df[_zscore_mask(df, column, threshold)].copy()


def apply_outlier_handling(df, column, method="iqr", mode="mark", threshold=None):
    """对异常值进行标记、替换（中位数）或删除，返回 (新 DataFrame, 异常值数量)。"""
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法无效")
    if mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式无效")
    if method == "iqr":
        mask = _iqr_mask(df, column)
    else:
        threshold = validate_threshold(threshold)
        mask = _zscore_mask(df, column, threshold)
    count = int(mask.sum())
    result = df.copy()
    if mode == "mark":
        result[column + MARK_COLUMN_SUFFIX] = mask.values
    elif mode == "replace":
        numeric = _numeric(df, column)
        median = numeric.median()
        result[column] = numeric.mask(mask, median)
    else:
        result = result[~mask].reset_index(drop=True)
    return result, count


# ---------------------------------------------------------------- 描述性统计

def get_descriptive_stats(df, column):
    """数值字段返回均值、中位数、标准差、极差、四分位数；分类字段返回频数、频率、众数与唯一值数。"""
    _require_column(df, column)
    series = df[column]
    if infer_field_type(series) == NUMERICAL:
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            raise ValueError("字段“%s”没有有效数值" % column)
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    values = series.dropna().map(str)
    counts = values.value_counts()
    total = int(counts.sum())
    counts_dict = {str(k): int(v) for k, v in counts.items()}
    freq_dict = {str(k): round(int(v) / total, 4) for k, v in counts.items()}
    mode = str(counts.index[0]) if len(counts) else None
    return {
        "counts": counts_dict,
        "frequencies": freq_dict,
        "mode": mode,
        "unique_count": int(len(counts)),
    }


# ---------------------------------------------------------------- 频数分布与相关

def frequency_distribution(df, column, method="width", bins=10):
    """数值字段频数分布表，支持等宽（width）与等频（frequency）分箱。"""
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数必须为不小于 2 的整数")
    values = _numeric(df, column).dropna()
    if values.empty:
        raise ValueError("字段“%s”没有有效数值" % column)
    if method == "width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts().sort_index()
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(v) for v in counts.values],
    })
    table["频率"] = (table["频数"] / total).round(4)
    table["累计频率"] = table["频率"].cumsum().round(4)
    return table


def correlation_coefficient(df, column_a, column_b, method="pearson"):
    """计算两个数值字段之间的相关系数（pearson / spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效")
    if column_a == column_b:
        raise ValueError("请选择两个不同的字段")
    a = _numeric(df, column_a)
    b = _numeric(df, column_b)
    pair = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本不足 3 条，无法计算相关系数")
    value = pair["a"].corr(pair["b"], method=method)
    if pd.isna(value):
        raise ValueError("相关系数无法计算（字段可能为常量）")
    return float(value)


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效")
    numeric = pd.DataFrame({c: _numeric(df, c) for c in columns})
    return numeric.corr(method=method).round(4)
