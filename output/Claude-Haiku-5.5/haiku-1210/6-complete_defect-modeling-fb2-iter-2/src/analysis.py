"""统计分析模块：字段类型识别、IQR异常值检测、描述性统计、频数分布与相关系数分析。"""
from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd


def require_columns(df: pd.DataFrame, columns: Sequence[str]) -> None:
    """检查字段是否存在，不存在则抛出 KeyError（中文提示）。"""
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise KeyError(f"字段不存在: {', '.join(map(str, missing))}")


def infer_data_type(series: pd.Series) -> str:
    """识别字段类型：numerical（数值）/ categorical（分类）/ date（日期）。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(300).astype(str)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return "numerical"
    with warnings_silenced():
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def require_numeric(df: pd.DataFrame, column: str) -> pd.Series:
    """返回数值型序列；文本形式的数字会被转换，非数值字段抛出 ValueError。"""
    require_columns(df, [column])
    series = df[column]
    if pd.api.types.is_numeric_dtype(series):
        return series
    if infer_data_type(series) == "numerical":
        return pd.to_numeric(series, errors="coerce")
    raise ValueError(f"字段 '{column}' 不是数值型字段，无法进行该操作")


class warnings_silenced:
    """临时屏蔽 pandas 的解析警告的上下文管理器。"""

    def __enter__(self):
        import warnings

        self._ctx = warnings.catch_warnings()
        self._ctx.__enter__()
        warnings.simplefilter("ignore")
        return self

    def __exit__(self, exc_type, exc, tb):
        return self._ctx.__exit__(exc_type, exc, tb)


def compute_iqr_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float, float, float]:
    """计算 IQR 边界，返回 (下界, 上界, Q1, Q3)。下界=Q1-1.5*IQR，上界=Q3+1.5*IQR。"""
    series = require_numeric(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值")
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常记录所在的行。"""
    lower, upper, _, _ = compute_iqr_bounds(df, column)
    series = require_numeric(df, column)
    mask = (series < lower) | (series > upper)
    return df.loc[mask.fillna(False).astype(bool)].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """
    描述性统计。
    数值字段返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类字段返回: counts, frequencies, mode, unique_count
    """
    require_columns(df, [column])
    if infer_data_type(df[column]) == "numerical":
        series = require_numeric(df, column).dropna()
        if series.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值")
        return {
            "mean": float(series.mean()),
            "median": float(series.median()),
            "std": float(series.std()),
            "range": float(series.max() - series.min()),
            "quartiles": {
                "25%": float(series.quantile(0.25)),
                "75%": float(series.quantile(0.75)),
            },
        }

    values = df[column].dropna().astype(str)
    counts = values.value_counts()
    total = int(counts.sum()) if not counts.empty else 0
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): (float(v) / total if total else 0.0) for k, v in counts.items()},
        "mode": str(counts.index[0]) if not counts.empty else None,
        "unique_count": int(counts.size),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "width", bins: int = 10) -> pd.DataFrame:
    """
    数值字段频数分布表。
    method: "width" 等宽分箱；"frequency" 等频分箱。
    返回列: lower_bound, upper_bound, frequency
    """
    if method not in ("width", "frequency"):
        raise ValueError("分箱方式只能是 width（等宽）或 frequency（等频）")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数")
    series = require_numeric(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值")
    if method == "width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows: List[Dict[str, Any]] = []
    for interval, count in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "frequency": int(count),
        })
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "frequency"])


def correlation_matrix(df: pd.DataFrame, columns: Sequence[str], method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵，method 可选 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能是 pearson 或 spearman")
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要选择 2 个数值字段")
    numeric = pd.DataFrame({c: require_numeric(df, c) for c in columns})
    return numeric.corr(method=method)
