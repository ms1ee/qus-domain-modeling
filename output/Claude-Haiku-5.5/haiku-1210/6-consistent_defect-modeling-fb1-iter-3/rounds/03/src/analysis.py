"""统计分析模块：字段元数据、缺失统计、异常值检测、描述性统计、
频数分布与相关系数。"""
from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

from data_processor import check_column, infer_data_type, is_numeric_series

CATEGORICAL_UNIQUE_THRESHOLD = 10
IQR_MULTIPLIER = 1.5
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")


def is_numerical_field(series: pd.Series) -> bool:
    """数值字段（用于描述性统计）：数值类型字段。"""
    return is_numeric_series(series)


def is_categorical_field(series: pd.Series) -> bool:
    """分类字段（用于元数据与分类统计）：非数值字段，或去重取值不超过 10 个的数值字段。"""
    if not is_numeric_series(series):
        return True
    return series.dropna().nunique() <= CATEGORICAL_UNIQUE_THRESHOLD


def get_field_metadata(df: pd.DataFrame) -> List[Dict]:
    """解析字段元数据：字段名、数据类型、去重值个数、缺失比例、是否分类字段。
    文本字段不作为分类字段；分类字段仅指取值较少的数值字段。"""
    report: List[Dict] = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        distinct = int(series.dropna().nunique())
        missing = float(series.isna().mean()) if total else 0.0
        data_type = infer_data_type(series)
        is_categorical = data_type == "numerical" and distinct <= CATEGORICAL_UNIQUE_THRESHOLD
        report.append({
            "name": str(column),
            "dataType": data_type,
            "distinctCount": distinct,
            "missingProportion": missing,
            "isCategorical": bool(is_categorical),
        })
    return report


def get_missing_record_stats(df: pd.DataFrame) -> Dict:
    """缺失值统计（按记录维度）。"""
    total = len(df)
    missing_records = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "records_with_missing": missing_records,
        "complete_records": total - missing_records,
        "missing_proportion": (missing_records / total) if total else 0.0,
    }


def outlier_mask_iqr(df: pd.DataFrame, column: str) -> pd.Series:
    """IQR 方法识别异常值，返回布尔掩码。"""
    check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法进行 IQR 异常值检测。")
    series = df[column].astype(float)
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1
    lower = q1 - IQR_MULTIPLIER * iqr
    upper = q3 + IQR_MULTIPLIER * iqr
    mask = (series < lower) | (series > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """返回通过 IQR 方法识别出的异常值记录。"""
    mask = outlier_mask_iqr(df, column)
    return df[mask]


def outlier_mask_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.Series:
    """Z-score 方法识别异常值：|z| > threshold。"""
    check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法进行 Z-score 异常值检测。")
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    series = df[column].astype(float)
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(False, index=df.index)
    zscores = (series - series.mean()) / std
    return (zscores.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """返回通过 Z-score 方法识别出的异常值记录。"""
    mask = outlier_mask_zscore(df, column, threshold)
    return df[mask]


def _py_value(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if hasattr(value, "item") else value


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段返回：mean、median、std、range、quartiles（含 "25%"、"75%"）。
    非数值字段返回：counts（值->频数）、frequencies（值->频率）、mode、unique_count。
    """
    check_column(df, column)
    series = df[column]
    if is_numerical_field(series):
        values = series.dropna().astype(float)
        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": float(q1), "75%": float(q3)},
        }

    non_null = series.dropna()
    total = len(non_null)
    value_counts = non_null.value_counts()
    counts = {_py_value(k): int(v) for k, v in value_counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    modes = non_null.mode(dropna=True)
    mode = _py_value(modes.iloc[0]) if not modes.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def get_frequency_distribution(df: pd.DataFrame, column: str,
                               method: str = "equal_width", bins: int = 10) -> pd.DataFrame:
    """数值字段频数分布表，支持等宽分箱（equal_width）与等频分箱（equal_frequency）。"""
    check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法生成频数分布。")
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式必须为 equal_width（等宽）或 equal_frequency（等频）。")
    if bins is None or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")

    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")

    counts = categories.value_counts(sort=False)
    rows = []
    for interval, count in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "count": int(count),
        })
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "count"])


def get_correlation_matrix(df: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    """计算所有数值字段之间的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    numeric_columns = [c for c in df.columns if is_numeric_series(df[c])]
    if len(numeric_columns) < 2:
        raise ValueError("数值字段不足两个，无法计算相关系数。")
    return df[numeric_columns].astype(float).corr(method=method)


def get_correlation(df: pd.DataFrame, column_a: str, column_b: str,
                    method: str = "pearson") -> float:
    """计算两个数值字段之间的相关系数。"""
    check_column(df, column_a)
    check_column(df, column_b)
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if column_a == column_b:
        raise ValueError("请选择两个不同的字段。")
    pair = df[[column_a, column_b]].apply(pd.to_numeric, errors="coerce").dropna()
    if len(pair) < 3:
        raise ValueError("有效数据不足 3 条，无法计算相关系数。")
    coefficient = pair[column_a].corr(pair[column_b], method=method)
    if pd.isna(coefficient):
        raise ValueError("无法计算相关系数（可能某字段方差为 0）。")
    return float(coefficient)
