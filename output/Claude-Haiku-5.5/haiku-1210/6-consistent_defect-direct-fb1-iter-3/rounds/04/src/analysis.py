"""统计分析：异常值检测、Z-score 标准化、描述性统计与数据分布分析。

本模块不依赖包内相对导入，可作为顶层模块直接导入。
"""

import numpy as np
import pandas as pd

CATEGORY_THRESHOLD = 10


def _is_numeric_column(series):
    """数值型字段（布尔字段除外）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _is_numerical_field(series):
    """统计意义上的数值字段：数值型且唯一值数量超过阈值。"""
    return _is_numeric_column(series) and series.dropna().nunique() > CATEGORY_THRESHOLD


def _numeric_series(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if not _is_numeric_column(series):
        raise ValueError(f"字段 {column} 不是数值型字段，无法进行该分析。")
    return series


def _py(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if hasattr(value, "item") else value


def iqr_bounds(df, column):
    """返回 IQR 法的异常判定下界与上界。"""
    s = _numeric_series(df, column).dropna()
    if s.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = s.quantile(0.25)
    q3 = s.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常记录行。"""
    lower, upper = iqr_bounds(df, column)
    s = _numeric_series(df, column)
    mask = ((s < lower) | (s > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def zscore_values(df, column):
    """计算 Z-score 标准化值 (x - mean) / std。标准差为 0 时结果全为 0。"""
    s = _numeric_series(df, column).astype(float)
    std = s.std()
    mean = s.mean()
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=s.index)
    return (s - mean) / std


def zscore_normalize(df, column, output_column=None):
    """Z-score 标准化转换，结果保存为新列（默认 字段名_zscore）。"""
    out_col = output_column or f"{column}_zscore"
    out = df.copy()
    out[out_col] = zscore_values(df, column)
    return out


def detect_outlier_mask(df, column, method="iqr", threshold=3.0):
    """返回异常值布尔掩码。method: iqr 或 zscore（zscore 需要阈值）。"""
    s = _numeric_series(df, column)
    if method == "iqr":
        lower, upper = iqr_bounds(df, column)
        return ((s < lower) | (s > upper)).fillna(False).astype(bool)
    if method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        return (zscore_values(df, column).abs() > threshold).fillna(False).astype(bool)
    raise ValueError("不支持的异常值检测方法。")


def handle_outliers(df, column, method="iqr", action="mark", threshold=3.0):
    """异常值处理。

    action:
      mark   新增“字段_异常标记”列，不修改原值
      nan    异常值替换为空值
      median 异常值替换为中位数
      clip   异常值截断至边界（IQR 边界或 mean±threshold*std）
    """
    mask = detect_outlier_mask(df, column, method, threshold)
    out = df.copy()
    if action == "mark":
        out[f"{column}_异常标记"] = mask
        return out
    out[column] = out[column].astype(float)
    if action == "nan":
        out.loc[mask, column] = np.nan
    elif action == "median":
        out.loc[mask, column] = out[column].median()
    elif action == "clip":
        if method == "iqr":
            lower, upper = iqr_bounds(df, column)
        else:
            s = _numeric_series(df, column)
            mean = float(s.mean())
            std = float(s.std())
            lower, upper = mean - threshold * std, mean + threshold * std
        out[column] = out[column].clip(lower, upper)
    else:
        raise ValueError("不支持的异常值处理方式。")
    return out


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段（唯一值数量超过 10）返回：mean, median, std, range, quartiles{"25%","75%"}
    分类字段返回：counts, frequencies, mode, unique_count
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    valid = series.dropna()
    if _is_numerical_field(series):
        q1 = float(valid.quantile(0.25))
        q3 = float(valid.quantile(0.75))
        return {
            "mean": float(valid.mean()),
            "median": float(valid.median()),
            "std": float(valid.std()),
            "range": float(valid.max() - valid.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }
    counts = valid.value_counts()
    total = int(counts.sum())
    count_dict = {_py(k): int(v) for k, v in counts.items()}
    freq_dict = {_py(k): (int(v) / total if total else 0.0) for k, v in counts.items()}
    modes = valid.mode()
    mode = _py(modes.iloc[0]) if not modes.empty else None
    return {
        "counts": count_dict,
        "frequencies": freq_dict,
        "mode": mode,
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。method: width 等宽分箱，freq 等频分箱。"""
    s = _numeric_series(df, column).dropna()
    if s.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "width":
        cats = pd.cut(s, bins=bins)
    elif method == "freq":
        cats = pd.qcut(s, q=bins, duplicates="drop")
    else:
        raise ValueError("不支持的分箱方式。")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率"] = (result["频数"] / total).round(4) if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能是 pearson 或 spearman。")
    numeric_cols = [c for c in df.columns if _is_numeric_column(df[c])]
    if len(numeric_cols) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    return df[numeric_cols].corr(method=method)
