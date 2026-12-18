"""数据内容清洗与统计分析：异常值检测、Z-score、描述性统计、频数分布、相关系数。"""
import numpy as np
import pandas as pd

OUTLIER_REPLACE_MODES = {
    "bound": "边界值替换",
    "median": "中位数替换",
    "null": "置为缺失值",
}
CORRELATION_METHODS = {"pearson": "Pearson", "spearman": "Spearman"}
BINNING_METHODS = {"width": "等宽分箱", "freq": "等频分箱"}


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段“{column}”不存在。")


def _numeric(df, column):
    _check_column(df, column)
    series = pd.to_numeric(df[column], errors="coerce")
    if series.notna().sum() == 0:
        raise ValueError(f"字段“{column}”不是有效的数值字段。")
    return series


def iqr_bounds(df, column):
    """返回 IQR 方法的下界与上界（Q1-1.5*IQR，Q3+1.5*IQR）。"""
    values = _numeric(df, column).dropna()
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别异常值，返回异常值所在的记录（DataFrame）。"""
    series = _numeric(df, column)
    lower, upper = iqr_bounds(df, column)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def mark_outliers_iqr(df, column):
    """新增布尔字段“{字段}_异常标记”，标记每条记录是否为 IQR 异常值。"""
    series = _numeric(df, column)
    lower, upper = iqr_bounds(df, column)
    result = df.copy()
    flag = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    result[f"{column}_异常标记"] = flag
    return result


def replace_outliers(df, column, mode):
    """处理 IQR 异常值：bound 边界值替换 / median 中位数替换 / null 置为缺失值。"""
    if mode not in OUTLIER_REPLACE_MODES:
        raise ValueError("异常值处理方式无效。")
    series = _numeric(df, column)
    lower, upper = iqr_bounds(df, column)
    outlier_mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    result = df.copy()
    if mode == "bound":
        result[column] = series.clip(lower=lower, upper=upper)
    elif mode == "median":
        result[column] = series.where(~outlier_mask, series.median())
    else:
        result[column] = series.where(~outlier_mask, np.nan)
    return result


def zscore_normalize(df, columns):
    """Z-score 标准化：为每个数值字段新增“{字段}_Z分数”列（标准差为0时结果为0）。"""
    result = df.copy()
    for col in columns:
        series = _numeric(df, col)
        mean = series.mean()
        std = series.std()
        if pd.isna(std) or std == 0:
            z = pd.Series(0.0, index=series.index)
        else:
            z = (series - mean) / std
        result[f"{col}_Z分数"] = z
    return result


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean, median, std, range, quartiles({"25%", "75%"})
    分类字段返回：counts, frequencies, mode, unique_count
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            return {"mean": None, "median": None, "std": None, "range": None,
                    "quartiles": {"25%": None, "75%": None}}
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    values = series.dropna()
    counts = values.value_counts()
    total = int(counts.sum())
    counts_dict = {k: int(v) for k, v in counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    mode = counts.index[0] if not counts.empty else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表，method: width 等宽分箱 / freq 等频分箱。"""
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效。")
    if bins < 1:
        raise ValueError("分箱数必须大于等于 1。")
    values = _numeric(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(v) for v in counts.values],
    })
    result["频率(%)"] = (result["频数"] / total * 100).round(2) if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵，method: pearson / spearman。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效。")
    if len(columns) < 2:
        raise ValueError("相关分析至少需要选择 2 个数值字段。")
    data = pd.DataFrame({col: _numeric(df, col) for col in columns})
    return data.corr(method=method).round(4)
