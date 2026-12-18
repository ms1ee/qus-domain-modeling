"""统计分析模块：字段类型识别、描述性统计、异常检测、频数分布与相关分析。"""

import re

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

CATEGORICAL_MAX_DISTINCT = 10
_DATE_PATTERN = re.compile(
    r"^\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}([ T]\d{1,2}:\d{2}(:\d{2})?)?\s*$"
)


def infer_column_type(series):
    """识别字段类型：返回 '数值型' / '文本型' / '日期型'。"""
    values = series.dropna()
    if values.empty or is_bool_dtype(values):
        return "文本型"
    if is_datetime64_any_dtype(values):
        return "日期型"
    if is_numeric_dtype(values):
        return "数值型"
    sample = values.astype(str).head(50)
    if all(_DATE_PATTERN.match(text) for text in sample):
        return "日期型"
    return "文本型"


def is_numeric_column(series):
    """判断字段是否为数值型。"""
    return infer_column_type(series) == "数值型"


def is_numerical_field(series):
    """数值字段：数值型且唯一值数量多于 10。"""
    return is_numeric_column(series) and series.dropna().nunique() > CATEGORICAL_MAX_DISTINCT


def require_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def require_numeric_column(df, column):
    """校验字段为数值型并返回 float 类型的 Series。"""
    require_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return pd.to_numeric(df[column], errors="coerce").astype(float)


def _to_py(value):
    if isinstance(value, np.generic):
        return value.item()
    return value


def iqr_bounds(values):
    """返回 IQR 算法的下界与上界 (lower, upper)。"""
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def iqr_outlier_mask(values):
    """IQR 异常值布尔掩码。"""
    lower, upper = iqr_bounds(values)
    return ((values < lower) | (values > upper)).astype(bool)


def zscore_stats(values):
    """返回 (均值, 标准差)。"""
    return float(values.mean()), float(values.std())


def zscore_values(values):
    """Z-score 标准化值；标准差无效时返回全 0 序列。"""
    mean, std = zscore_stats(values)
    if std > 0:
        return (values - mean) / std
    return values * 0.0


def zscore_outlier_mask(values, threshold):
    """Z-score 异常值布尔掩码（|z| > threshold）。"""
    z = zscore_values(values)
    return (z.abs() > threshold).astype(bool)


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段（数值型且唯一值 > 10）：mean, median, std, range, quartiles。
    分类字段（数值型且唯一值 <= 10）：counts, frequencies, mode, unique_count。
    文本/日期字段：mode, unique_count。
    """
    require_column(df, column)
    series = df[column]
    ctype = infer_column_type(series)
    valid = series.dropna()

    if ctype == "数值型" and valid.nunique() > CATEGORICAL_MAX_DISTINCT:
        values = require_numeric_column(df, column).dropna()
        quartiles = values.quantile([0.25, 0.75])
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.iloc[0]),
                "75%": float(quartiles.iloc[1]),
            },
        }

    if ctype == "数值型":
        total = len(valid)
        counts = valid.value_counts(sort=True)
        counts_dict = {_to_py(key): int(value) for key, value in counts.items()}
        frequencies = {
            _to_py(key): (int(value) / total if total else 0.0)
            for key, value in counts.items()
        }
        mode = _to_py(counts.index[0]) if len(counts) else None
        return {
            "counts": counts_dict,
            "frequencies": frequencies,
            "mode": mode,
            "unique_count": int(valid.nunique()),
        }

    counts = valid.value_counts(sort=True)
    mode = _to_py(counts.index[0]) if len(counts) else None
    return {"mode": mode, "unique_count": int(valid.nunique())}


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常记录所在的行。"""
    values = require_numeric_column(df, column)
    if values.dropna().empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    mask = iqr_outlier_mask(values)
    return df.loc[mask].copy()


def frequency_distribution(df, column, bins=10, method="equal_width"):
    """数值字段频数分布表，支持等宽（equal_width）与等频（equal_frequency）分箱。"""
    values = require_numeric_column(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为不小于 1 的整数。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法无效，请选择 equal_width 或 equal_frequency。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame(
        {
            "区间": [str(interval) for interval in counts.index],
            "频数": counts.astype(int).values,
        }
    )
    table["频率"] = table["频数"] / total if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，请选择 pearson 或 spearman。")
    numeric = df.select_dtypes(include="number")
    numeric = numeric.loc[:, [c for c in numeric.columns if not is_bool_dtype(numeric[c])]]
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    return numeric.corr(method=method)
