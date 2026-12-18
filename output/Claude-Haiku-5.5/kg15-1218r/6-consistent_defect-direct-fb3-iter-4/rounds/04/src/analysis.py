"""统计分析模块：异常检测、描述性统计、分布分析与相关性分析。"""
import numpy as np
import pandas as pd

CATEGORY_THRESHOLD = 10  # 去重值不超过该数量的数值字段视为分类字段
NUMERIC_CONVERT_RATIO = 0.9  # 对象列中可转换为数字的比例达到该值即视为数值字段


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _check_numeric(df, column):
    _check_column(df, column)
    s = df[column]
    if not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def _py(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def as_numeric_series(series):
    """若字段可视为数值，返回数值序列；否则返回 None。

    数值类型直接返回；对象列中若大部分非空值（不少于 90%）可转换为数字，
    则返回转换后的序列，无法转换的值视为缺失。
    """
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series
    non_null = series.dropna()
    if non_null.empty:
        return None
    coerced = pd.to_numeric(non_null, errors="coerce")
    ratio = coerced.notna().sum() / len(non_null)
    if coerced.notna().any() and ratio >= NUMERIC_CONVERT_RATIO:
        return pd.to_numeric(series, errors="coerce")
    return None


def _is_numerical_values(num):
    """判断数值序列是否属于数值字段。

    去重值数量大于阈值，或含有非整数值（如 2.5）的字段视为数值字段；
    其余整数编码的低基数字段视为分类字段。
    """
    clean = num.dropna()
    if clean.empty:
        return False
    if clean.nunique() > CATEGORY_THRESHOLD:
        return True
    return bool((clean.astype(float) % 1 != 0).any())


def is_numerical_field(series):
    """数值字段判定。"""
    num = as_numeric_series(series)
    if num is None:
        return False
    return _is_numerical_values(num)


def iqr_bounds(series):
    """返回 IQR 算法的下界与上界。"""
    s = series.dropna()
    q1 = s.quantile(0.25)
    q3 = s.quantile(0.75)
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def iqr_outlier_mask(df, column):
    """返回 IQR 异常值布尔掩码。"""
    _check_numeric(df, column)
    lower, upper = iqr_bounds(df[column])
    s = df[column]
    mask = (s < lower) | (s > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常行。"""
    mask = iqr_outlier_mask(df, column)
    return df[mask].copy()


def zscore_values(series):
    """Z-score 标准化：(x - 均值) / 总体标准差；标准差为 0 时返回 0。"""
    s = series.astype(float)
    mean = s.mean()
    std = s.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=series.index)
    return (s - mean) / std


def zscore_outlier_mask(df, column, threshold):
    """根据用户指定阈值，标记 |Z| 大于阈值的记录。"""
    _check_numeric(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    z = zscore_values(df[column])
    return (z.abs() > threshold).fillna(False).astype(bool)


def missing_record_stats(df):
    """按记录维度统计缺失情况：每条记录含缺失字段的数量分布。"""
    if len(df) == 0:
        return pd.DataFrame(columns=["缺失字段数", "记录数", "占比(%)"])
    missing_per_row = df.isna().sum(axis=1)
    dist = missing_per_row.value_counts().sort_index()
    total = len(df)
    result = pd.DataFrame({
        "缺失字段数": dist.index.astype(int),
        "记录数": dist.values.astype(int),
        "占比(%)": np.round(dist.values / total * 100, 2),
    })
    return result


def _categorical_stats(series):
    clean = series.dropna()
    total = len(clean)
    vc = clean.value_counts(sort=True)
    counts = {_py(k): int(v) for k, v in vc.items()}
    frequencies = {_py(k): (float(v) / total if total else 0.0) for k, v in vc.items()}
    mode = _py(vc.index[0]) if len(vc) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(vc)),
    }


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回 mean/median/std/range/quartiles，其中 std 为总体标准差（ddof=0）；
    分类字段返回 counts/frequencies/mode/unique_count。
    """
    _check_column(df, column)
    s = df[column]
    num = as_numeric_series(s)
    if num is not None and _is_numerical_values(num):
        clean = num.dropna().astype(float)
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std(ddof=0)),
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }
    return _categorical_stats(s)


def frequency_distribution(df, column, bins=10, method="width"):
    """生成数值字段频数分布表，支持等宽(width)与等频(frequency)分箱。"""
    _check_numeric(df, column)
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为大于 0 的整数。")
    s = df[column].dropna().astype(float)
    if len(s) == 0:
        raise ValueError("该字段没有有效数值数据。")
    if method == "width":
        cats = pd.cut(s, bins=bins, include_lowest=True)
    elif method == "frequency":
        cats = pd.qcut(s, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法只能为 width（等宽）或 frequency（等频）。")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    freq_values = counts.values.astype(int)
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": freq_values,
        "频率": np.round(freq_values / total, 4) if total else 0.0,
        "累计频数": np.cumsum(freq_values),
    })
    return result


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson / spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能为 pearson 或 spearman。")
    if columns:
        for c in columns:
            _check_numeric(df, c)
        numeric_df = df[list(columns)]
    else:
        numeric_df = df.select_dtypes(include="number")
        numeric_df = numeric_df.loc[:, [c for c in numeric_df.columns
                                        if not pd.api.types.is_bool_dtype(numeric_df[c])]]
    if numeric_df.shape[1] < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return numeric_df.corr(method=method)
