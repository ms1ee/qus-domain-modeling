"""统计分析模块：描述性统计、异常值检测、缺失值统计、频数分布与相关系数。"""
import numpy as np
import pandas as pd


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _py(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def to_numeric_series(df, column):
    """将字段转换为数值序列（无法转换的值记为缺失）。"""
    _check_column(df, column)
    series = pd.to_numeric(df[column], errors="coerce")
    if series.dropna().empty:
        raise ValueError(f"字段 '{column}' 不包含可用的数值数据。")
    return series


def iqr_bounds(series, factor=1.5):
    """计算 IQR 上下界：[Q1 - factor*IQR, Q3 + factor*IQR]。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("没有可用于计算的数值数据。")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - factor * iqr), float(q3 + factor * iqr)


def zscore_bounds(series, threshold=3.0):
    """计算 Z-score 上下界：[mean - t*std, mean + t*std]。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("没有可用于计算的数值数据。")
    mean = values.mean()
    std = values.std()
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或数据不足，无法计算Z-score边界。")
    return float(mean - threshold * std), float(mean + threshold * std)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    series = to_numeric_series(df, column)
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return df.loc[mask].copy()


def detect_outliers_zscore(df, column, threshold=3.0):
    """使用 Z-score 阈值识别异常值，返回异常值所在的行。"""
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    series = to_numeric_series(df, column)
    lower, upper = zscore_bounds(series, threshold)
    mask = (series < lower) | (series > upper)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean, median, std, range, quartiles({"25%","75%"})。
    分类字段返回：counts, frequencies, mode, unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 '{column}' 无有效数据。")
        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": float(q1), "75%": float(q3)},
        }
    values = series.dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 无有效数据。")
    value_counts = values.value_counts()
    total = int(value_counts.sum())
    counts = {_py(k): int(v) for k, v in value_counts.items()}
    frequencies = {_py(k): float(v) / total for k, v in value_counts.items()}
    mode = _py(value_counts.index[0])
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def missing_statistics(df):
    """缺失值统计：按字段、按记录维度以及整体摘要。"""
    total = len(df)
    field_missing = [int(df[c].isna().sum()) for c in df.columns]
    by_field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": field_missing,
    })
    ratio = by_field["缺失数"] / total if total else 0.0
    by_field["缺失比例"] = ratio
    by_field["缺失比例"] = by_field["缺失比例"].round(4)

    missing_per_row = df.isna().sum(axis=1)
    by_record = (
        missing_per_row.value_counts()
        .sort_index()
        .rename_axis("缺失字段数")
        .reset_index(name="记录数")
    )
    summary = {
        "总记录数": total,
        "含缺失值记录数": int((missing_per_row > 0).sum()),
        "缺失值总数": int(df.isna().sum().sum()),
    }
    return {"by_field": by_field, "by_record": by_record, "summary": summary}


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表，method: 'width'（等宽）或 'frequency'（等频）。"""
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分组数量必须为不小于2的整数。")
    values = to_numeric_series(df, column).dropna()
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 'width' 或 'frequency'。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = (table["频数"] / total).round(4) if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段之间的相关系数矩阵，method: 'pearson' 或 'spearman'。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns is None:
        columns = list(df.columns)
    for col in columns:
        _check_column(df, col)
    data = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    data = data.dropna(axis=1, how="all")
    if data.shape[1] < 2:
        raise ValueError("至少需要两个有效数值字段才能计算相关系数。")
    return data.corr(method=method).round(4)
