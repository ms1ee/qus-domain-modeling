"""统计分析模块：IQR异常值检测、Z-score标准化、描述性统计、频率分布与相关性分析。"""

import numpy as np
import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")
OUTLIER_MARK_SUFFIX = "_异常标记"
ZSCORE_SUFFIX = "_zscore"


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def _is_numeric(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _numeric_series(df, column):
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(series):
    """计算 IQR 统计量，返回 (Q1, Q3, 下界, 上界)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法计算IQR。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def _iqr_mask(series, lower, upper):
    values = pd.to_numeric(series, errors="coerce")
    return ((values < lower) | (values > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    _numeric_series(df, column)
    _, _, lower, upper = iqr_bounds(df[column])
    mask = _iqr_mask(df[column], lower, upper)
    return df.loc[mask].copy()


def zscore_series(series):
    """Z-score 标准化：(x - 均值) / 标准差。标准差为 0 时结果全为 0。"""
    values = pd.to_numeric(series, errors="coerce")
    std = values.std()
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.notna(), 0.0, np.nan), index=values.index)
    return (values - values.mean()) / std


def detect_outliers_zscore(df, column, threshold):
    """按 Z-score 阈值识别异常值（|z| > threshold），返回异常值所在的行。"""
    _numeric_series(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    z = zscore_series(df[column])
    mask = (z.abs() > threshold).fillna(False).astype(bool)
    return df.loc[mask].copy()


def handle_outliers_iqr(df, column, mode="mark"):
    """
    异常值处理（基于 IQR）。
    mode:
      "mark"    - 新增 '<字段>_异常标记' 列（True 表示异常）
      "replace" - 将异常值替换为 IQR 边界值（截断）
      "remove"  - 删除异常值所在行
    """
    _numeric_series(df, column)
    _, _, lower, upper = iqr_bounds(df[column])
    mask = _iqr_mask(df[column], lower, upper)
    result = df.copy()
    if mode == "mark":
        result[f"{column}{OUTLIER_MARK_SUFFIX}"] = mask
    elif mode == "replace":
        values = pd.to_numeric(result[column], errors="coerce")
        result[column] = values.clip(lower, upper)
    elif mode == "remove":
        result = result.loc[~mask].reset_index(drop=True)
    else:
        raise ValueError("异常值处理模式无效，可选: mark / replace / remove。")
    return result


def get_descriptive_stats(df, column):
    """
    描述性统计。
    数值字段返回: mean, median, std, range, quartiles({"25%","75%"})
    分类字段返回: counts, frequencies, mode, unique_count
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric(series):
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            nan = float("nan")
            return {"mean": nan, "median": nan, "std": nan, "range": nan,
                    "quartiles": {"25%": nan, "75%": nan}}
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

    valid = series.dropna()
    value_counts = valid.value_counts()
    total = int(value_counts.sum())
    counts = {k: int(v) for k, v in value_counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df, column, method="width", bins=10):
    """
    数值字段频率分布表。
    method: "width" 等宽分箱 / "frequency" 等频分箱。
    返回包含 区间、频数、频率、累计频数 的 DataFrame。
    """
    values = _numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频率分布。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式无效，可选: width / frequency。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    return pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
        "频率": (counts.values / total).round(4) if total else 0.0,
        "累计频数": counts.cumsum().values.astype(int),
    })


def correlation_coefficient(df, column1, column2, method="pearson"):
    """计算两个数值字段的相关系数（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选: pearson / spearman。")
    if column1 == column2:
        raise ValueError("请选择两个不同的字段。")
    a = _numeric_series(df, column1)
    b = _numeric_series(df, column2)
    pair = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(pair) < 3:
        raise ValueError("有效成对样本不足（至少需要 3 组成对数据）。")
    return float(pair["a"].corr(pair["b"], method=method))


def correlation_matrix(df, method="pearson"):
    """计算全部数值字段之间的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选: pearson / spearman。")
    numeric_cols = [c for c in df.columns if _is_numeric(df[c])]
    if len(numeric_cols) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数矩阵。")
    return df[numeric_cols].corr(method=method).round(4)
