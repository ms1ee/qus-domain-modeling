"""统计分析模块：描述性统计、异常值检测与处理、标准化、分布与相关性分析。"""

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from src.utils import infer_column_type


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    series = df[column]
    if infer_column_type(series) != "numerical":
        raise ValueError(f"字段 {column} 不是数值型字段。")
    return pd.to_numeric(series, errors="coerce")


def _py(value: Any) -> Any:
    if isinstance(value, pd.Timestamp):
        return str(value)
    if isinstance(value, np.generic):
        return value.item()
    return value


def iqr_bounds(df: pd.DataFrame, column: str) -> Dict[str, float]:
    """计算 IQR 统计量与异常值边界（下界 = Q1 - 1.5*IQR，上界 = Q3 + 1.5*IQR）。"""
    s = _numeric_series(df, column).dropna()
    if s.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    return {"q1": q1, "q3": q3, "iqr": iqr,
            "lower": q1 - 1.5 * iqr, "upper": q3 + 1.5 * iqr}


def _outlier_mask(series: pd.Series, bounds: Dict[str, float]) -> pd.Series:
    return (series < bounds["lower"]) | (series > bounds["upper"])


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别异常值，返回异常值所在的记录。"""
    series = _numeric_series(df, column)
    if series.dropna().empty:
        return df.iloc[0:0].copy()
    bounds = iqr_bounds(df, column)
    mask = _outlier_mask(series, bounds).fillna(False).to_numpy(dtype=bool)
    return df.loc[mask].copy()


def handle_outliers(df: pd.DataFrame, column: str, action: str) -> pd.DataFrame:
    """异常值处理：mark（标记）/ clip（截断到边界）/ median（替换为中位数）/ remove（删除记录）。"""
    series = _numeric_series(df, column)
    bounds = iqr_bounds(df, column)
    mask = _outlier_mask(series, bounds).to_numpy(dtype=bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "clip":
        result[column] = series.clip(lower=bounds["lower"], upper=bounds["upper"])
    elif action == "median":
        median = float(series.median())
        result[column] = series.mask(pd.Series(mask, index=series.index), median)
    elif action == "remove":
        result = result.loc[~mask].reset_index(drop=True)
    else:
        raise ValueError(f"不支持的异常值处理方式: {action}")
    return result


def zscore_normalize(df: pd.DataFrame, column: str, new_column: Optional[str] = None) -> pd.DataFrame:
    """Z-score 标准化：z = (x - 均值) / 总体标准差，结果写入新字段。"""
    series = _numeric_series(df, column)
    name = new_column or f"{column}_zscore"
    valid = series.dropna()
    result = df.copy()
    if valid.empty:
        result[name] = np.nan
        return result
    mean = float(valid.mean())
    std = float(valid.std(ddof=0))
    if std == 0 or np.isnan(std):
        z = pd.Series(np.where(series.isna(), np.nan, 0.0), index=series.index)
    else:
        z = (series - mean) / std
    result[name] = z
    return result


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值型字段返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类型字段返回: counts, frequencies, mode, unique_count
    """
    _check_column(df, column)
    series = df[column]
    if infer_column_type(series) == "numerical":
        num = pd.to_numeric(series, errors="coerce").dropna()
        if num.empty:
            return {"mean": None, "median": None, "std": None, "range": None,
                    "quartiles": {"25%": None, "75%": None}}
        return {
            "mean": float(num.mean()),
            "median": float(num.median()),
            "std": float(num.std()) if len(num) > 1 else 0.0,
            "range": float(num.max() - num.min()),
            "quartiles": {"25%": float(num.quantile(0.25)),
                          "75%": float(num.quantile(0.75))},
        }
    values = series.dropna()
    total = len(values)
    counts_series = values.value_counts()
    counts = {_py(k): int(v) for k, v in counts_series.items()}
    frequencies = {_py(k): (float(v) / total if total else 0.0)
                   for k, v in counts_series.items()}
    mode = _py(counts_series.index[0]) if not counts_series.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "equal_width") -> pd.DataFrame:
    """数值字段频数分布表，method 为 equal_width（等宽）或 equal_frequency（等频）。"""
    if bins < 2:
        raise ValueError("分箱数量不能少于 2。")
    series = _numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数值，无法生成分布表。")
    if method == "equal_width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式: {method}")
    counts = categories.value_counts(sort=False)
    total = len(series)
    freq_counts = counts.to_numpy().astype(int)
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": freq_counts,
        "频率": np.round(freq_counts / total, 4),
    })
    table["累计频数"] = np.cumsum(freq_counts)
    return table


def correlation(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能为 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值型字段。")
    data = pd.DataFrame({c: _numeric_series(df, c) for c in columns})
    return data.corr(method=method).round(4)
