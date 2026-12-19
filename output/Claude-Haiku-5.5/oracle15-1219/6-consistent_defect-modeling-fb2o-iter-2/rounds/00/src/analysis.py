"""统计分析模块：描述性统计、频数分布、相关分析、异常值检测与缺失统计。"""

from typing import Dict, Tuple

import pandas as pd

from .data_import import classify_field

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")


def _get_column(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    return df[column]


def _get_numeric(df: pd.DataFrame, column: str) -> pd.Series:
    series = _get_column(df, column)
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return series


def _to_py(value):
    return value.item() if hasattr(value, "item") else value


# ---------------- 异常值检测 ----------------

def iqr_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float, float, float]:
    """返回 (下界, 上界, Q1, Q3)，上下界按 1.5 倍 IQR 计算。"""
    series = _get_numeric(df, column).dropna()
    if series.empty:
        raise ValueError("该字段没有有效数值，无法计算四分位数。")
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3


def outlier_mask_iqr(df: pd.DataFrame, column: str) -> pd.Series:
    series = _get_numeric(df, column)
    lower, upper, _, _ = iqr_bounds(df, column)
    mask = (series < lower) | (series > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """返回使用 IQR 算法识别出的异常值所在记录。"""
    return df[outlier_mask_iqr(df, column)]


def zscore_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score 值：(x - 均值) / 总体标准差。标准差为 0 时全部返回 0。"""
    series = _get_numeric(df, column).astype(float)
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=series.index)
    return (series - mean) / std


def outlier_mask_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.Series:
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    z = zscore_series(df, column)
    return (z.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_zscore(df, column, threshold) -> pd.DataFrame:
    return df[outlier_mask_zscore(df, column, threshold)]


# ---------------- 描述性统计 ----------------

def _categorical_stats(non_null: pd.Series) -> dict:
    counts = non_null.value_counts()
    total = int(counts.sum())
    return {
        "counts": {_to_py(k): int(v) for k, v in counts.items()},
        "frequencies": {_to_py(k): float(v) / total for k, v in counts.items()},
        "mode": _to_py(counts.idxmax()),
        "unique_count": int(len(counts)),
    }


def _date_stats(non_null: pd.Series) -> dict:
    dates = pd.to_datetime(non_null, errors="coerce").dropna()
    if dates.empty:
        raise ValueError("日期字段没有可解析的有效日期。")
    texts = non_null.astype(str)
    return {
        "type": "date",
        "min": dates.min().strftime("%Y-%m-%d"),
        "max": dates.max().strftime("%Y-%m-%d"),
        "unique_count": int(non_null.nunique()),
        "mode": str(texts.value_counts().index[0]),
    }


def _text_stats(non_null: pd.Series) -> dict:
    texts = non_null.astype(str)
    counts = texts.value_counts()
    lengths = texts.str.len()
    return {
        "type": "text",
        "unique_count": int(counts.size),
        "mode": str(counts.index[0]),
        "min_length": int(lengths.min()),
        "max_length": int(lengths.max()),
    }


def get_descriptive_stats(df, column) -> dict:
    """描述性统计。

    数值字段（唯一值 > 10）：返回 mean、median、std、range、quartiles（含 "25%"、"75%"）。
    分类字段（数值字段且唯一值 <= 10）：返回 counts、frequencies、mode、unique_count。
    文本字段与日期字段返回对应的补充统计信息（含 "type" 键）。
    """
    series = _get_column(df, column)
    info = classify_field(series)
    non_null = series.dropna()
    if non_null.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")
    if info["dataType"] == "numerical":
        if info["isCategorical"]:
            return _categorical_stats(non_null)
        values = non_null.astype(float)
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
    if info["dataType"] == "date":
        return _date_stats(non_null)
    return _text_stats(non_null)


# ---------------- 数据分布与相关分析 ----------------

def frequency_distribution(df, column, method="equal_width", bins=10) -> pd.DataFrame:
    """数值字段频数分布表（等宽或等频分箱）。"""
    if method not in BINNING_METHODS:
        raise ValueError("分箱方法仅支持 equal_width（等宽）或 equal_frequency（等频）。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数量必须为不小于 2 的整数。")
    series = _get_numeric(df, column).dropna().astype(float)
    if series.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "频数": int(count),
            "频率": float(count) / total,
            "累计频率": float(cumulative) / total,
        })
    return pd.DataFrame(rows, columns=["区间", "频数", "频率", "累计频率"])


def correlation_matrix(df, columns, method="pearson") -> pd.DataFrame:
    """数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关分析至少需要两个数值字段。")
    for column in columns:
        _get_numeric(df, column)
    return df[columns].astype(float).corr(method=method)


# ---------------- 缺失统计（按记录维度） ----------------

def missing_record_stats(df: pd.DataFrame) -> Dict[str, float]:
    total = int(len(df))
    with_missing = int(df.isna().any(axis=1).sum())
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": total - with_missing,
        "missing_proportion": (with_missing / total) if total else 0.0,
    }
