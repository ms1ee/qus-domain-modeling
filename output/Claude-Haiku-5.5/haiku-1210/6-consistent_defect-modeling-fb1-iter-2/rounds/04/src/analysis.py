"""统计分析：描述性统计、IQR 异常检测与处理、Z-score 标准化、频数分布与相关系数。"""

from __future__ import annotations

import os
import sys

import pandas as pd

try:
    from .data_processor import (
        CATEGORY_THRESHOLD,
        count_distinct,
        is_numeric_column,
        to_numeric_series,
    )
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from data_processor import (  # noqa: E402
        CATEGORY_THRESHOLD,
        count_distinct,
        is_numeric_column,
        to_numeric_series,
    )

BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")
OUTLIER_HANDLING_MODES = ("mark", "bound", "median")
ZSCORE_HANDLING_MODES = ("mark", "median")
IQR_MULTIPLIER = 1.5


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段“{column}”不是数值型字段，无法执行该操作。")


def compute_iqr_bounds(series: pd.Series) -> tuple[float, float, float, float]:
    """返回 (Q1, Q3, 下界, 上界)。"""
    numeric = to_numeric_series(series).dropna()
    if numeric.empty:
        raise ValueError("字段没有有效的数值数据。")
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def _iqr_mask(series: pd.Series):
    numeric = to_numeric_series(series)
    _, _, lower, upper = compute_iqr_bounds(series)
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    return numeric, mask, lower, upper


# ---------------------------------------------------------------------------
# 异常值检测与处理
# ---------------------------------------------------------------------------

def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别异常值，返回异常记录所在的行。"""
    _require_numeric(df, column)
    _, mask, _, _ = _iqr_mask(df[column])
    return df.loc[mask.to_numpy()].copy()


def handle_iqr_outliers(df: pd.DataFrame, column: str, handling_mode: str) -> pd.DataFrame:
    """IQR 异常处理。

    mark: 新增标记列，标记异常记录；
    bound: 将异常值截断到上下界；
    median: 将异常值替换为中位数。
    """
    _require_numeric(df, column)
    if handling_mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常处理方式无效。")
    result = df.copy()
    numeric, mask, lower, upper = _iqr_mask(result[column])
    if handling_mode == "mark":
        result[f"{column}_IQR异常标记"] = mask.to_numpy()
    elif handling_mode == "bound":
        result[column] = numeric.clip(lower=lower, upper=upper)
    else:
        result[column] = numeric.mask(mask, numeric.median())
    return result


def apply_zscore(df: pd.DataFrame, column: str, threshold: float,
                 handling_mode: str = "mark") -> pd.DataFrame:
    """Z-score 标准化：新增标准化列，并依据阈值处理异常值。

    handling_mode: mark（标记）或 median（中位数替换）。
    """
    _require_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    if handling_mode not in ZSCORE_HANDLING_MODES:
        raise ValueError("Z-score 异常处理方式无效。")
    result = df.copy()
    numeric = to_numeric_series(result[column])
    mean = numeric.mean()
    std = numeric.std()
    if pd.isna(std) or std == 0:
        zscore = pd.Series(0.0, index=numeric.index).where(numeric.notna())
    else:
        zscore = (numeric - mean) / std
    mask = (zscore.abs() > threshold).fillna(False).astype(bool)
    result[f"{column}_zscore"] = zscore
    if handling_mode == "mark":
        result[f"{column}_Z异常标记"] = mask.to_numpy()
    else:
        result[column] = numeric.mask(mask, numeric.median())
    return result


# ---------------------------------------------------------------------------
# 描述性统计
# ---------------------------------------------------------------------------

def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段（唯一值超过 10 个）：mean、median、std、range、quartiles。
    其他字段（分类字段）：counts、frequencies、mode、unique_count。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if is_numeric_column(series) and count_distinct(series) > CATEGORY_THRESHOLD:
        return _numeric_stats(series)
    return _categorical_stats(series)


def _numeric_stats(series: pd.Series) -> dict:
    numeric = to_numeric_series(series).dropna()
    if numeric.empty:
        raise ValueError("字段没有有效的数值数据。")
    std = float(numeric.std()) if len(numeric) > 1 else 0.0
    return {
        "mean": float(numeric.mean()),
        "median": float(numeric.median()),
        "std": std,
        "range": float(numeric.max() - numeric.min()),
        "quartiles": {
            "25%": float(numeric.quantile(0.25)),
            "75%": float(numeric.quantile(0.75)),
        },
    }


def _native(value):
    """将 numpy 标量转换为 Python 原生类型，保留原始取值。"""
    return value.item() if hasattr(value, "item") else value


def _categorical_stats(series: pd.Series) -> dict:
    valid = series.dropna()
    if valid.empty:
        return {"counts": {}, "frequencies": {}, "mode": None, "unique_count": 0}
    # 按首次出现顺序统计，保证结果确定
    order = list(valid.drop_duplicates())
    raw_counts = valid.value_counts(sort=False)
    counts = [int(raw_counts[value]) for value in order]
    total = float(sum(counts))
    keys = [_native(value) for value in order]
    # 最高频次者为众数；并列时取首次出现的取值（max 返回第一个最大值）
    mode_index = max(range(len(counts)), key=lambda i: counts[i])
    return {
        "counts": {key: count for key, count in zip(keys, counts)},
        "frequencies": {key: count / total for key, count in zip(keys, counts)},
        "mode": str(keys[mode_index]),
        "unique_count": len(keys),
    }


# ---------------------------------------------------------------------------
# 数据分布与相关分析
# ---------------------------------------------------------------------------

def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width",
                           bin_count: int = 10) -> pd.DataFrame:
    """数值字段频数分布表（等宽或等频分箱）。"""
    _require_numeric(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效，请选择等宽或等频分箱。")
    if not isinstance(bin_count, int) or bin_count < 2:
        raise ValueError("分箱数量必须为不小于 2 的整数。")
    numeric = to_numeric_series(df[column]).dropna()
    if numeric.empty:
        raise ValueError("字段没有有效的数值数据。")
    if method == "equal_width":
        categories = pd.cut(numeric, bins=bin_count, include_lowest=True)
    else:
        categories = pd.qcut(numeric, q=bin_count, duplicates="drop")
    counts = categories.value_counts(sort=False)
    intervals = list(counts.index)
    frequencies = counts.to_numpy(dtype=int)
    total = int(frequencies.sum())
    return pd.DataFrame({
        "下界": [float(interval.left) for interval in intervals],
        "上界": [float(interval.right) for interval in intervals],
        "频数": frequencies,
        "频率": frequencies / total if total else 0.0,
    })


def correlation_matrix(df: pd.DataFrame, columns: list[str], method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，请选择 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("请至少选择两个数值字段计算相关系数。")
    data = {}
    for column in columns:
        _require_numeric(df, column)
        data[column] = to_numeric_series(df[column])
    return pd.DataFrame(data).corr(method=method)
