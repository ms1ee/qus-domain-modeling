"""统计分析模块：异常值检测、描述性统计、频数分布与相关系数。"""

from __future__ import annotations

import pandas as pd

BINNING_METHODS = {"equal_width": "等宽分箱", "equal_frequency": "等频分箱"}
CORRELATION_METHODS = ("pearson", "spearman")


def _require_column(df, column) -> None:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("数据必须为 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def is_numeric_series(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _to_py(value):
    return value.item() if hasattr(value, "item") else value


def compute_iqr_bounds(series: pd.Series):
    """返回 (Q1, Q3, 下界, 上界)，使用 1.5 倍 IQR 规则。"""
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        raise ValueError("该字段没有有效的数值数据。")
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的行。"""
    _require_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError("IQR 异常值检测只适用于数值字段。")
    _, _, lower, upper = compute_iqr_bounds(df[column])
    values = df[column]
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """数值字段：均值、中位数、标准差、极差、四分位数；
    分类字段：频数、频率、众数、唯一值数量。"""
    _require_column(df, column)
    series = df[column].dropna()
    if is_numeric_series(df[column]):
        if series.empty:
            raise ValueError("该字段没有有效的数值数据。")
        std = float(series.std()) if len(series) > 1 else 0.0
        return {
            "mean": float(series.mean()),
            "median": float(series.median()),
            "std": std,
            "range": float(series.max() - series.min()),
            "quartiles": {
                "25%": float(series.quantile(0.25)),
                "75%": float(series.quantile(0.75)),
            },
        }

    counts = series.value_counts(dropna=True)
    total = int(counts.sum())
    counts_dict = {_to_py(k): int(v) for k, v in counts.items()}
    freq_dict = {_to_py(k): (int(v) / total if total else 0.0) for k, v in counts.items()}
    mode = _to_py(counts.index[0]) if len(counts) else None
    return {
        "counts": counts_dict,
        "frequencies": freq_dict,
        "mode": mode,
        "unique_count": int(series.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "equal_width", bin_count: int = 10) -> pd.DataFrame:
    """生成数值字段频数分布表（等宽或等频分箱）。"""
    _require_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError("频数分布只适用于数值字段。")
    if method not in BINNING_METHODS:
        raise ValueError("不支持的分箱方式。")
    if not isinstance(bin_count, int) or bin_count < 1:
        raise ValueError("分箱数必须为正整数。")
    series = pd.to_numeric(df[column], errors="coerce").dropna()
    if series.empty:
        raise ValueError("该字段没有有效的数值数据。")
    if method == "equal_width":
        cats = pd.cut(series, bins=bin_count, include_lowest=True)
    else:
        cats = pd.qcut(series, q=bin_count, duplicates="drop")
    counts = cats.value_counts(sort=False)
    intervals = list(counts.index)
    total = int(counts.sum())
    return pd.DataFrame({
        "区间下限": [float(i.left) for i in intervals],
        "区间上限": [float(i.right) for i in intervals],
        "频数": [int(v) for v in counts.values],
        "占比": [(int(v) / total if total else 0.0) for v in counts.values],
    })


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """计算多个数值字段之间的相关系数矩阵（Pearson / Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    for c in columns:
        _require_column(df, c)
    data = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    if data.dropna().shape[0] < 3:
        raise ValueError("有效样本量不足（至少需要 3 行完整数据）。")
    return data.corr(method=method)


def correlation_pair(df: pd.DataFrame, column1: str, column2: str, method: str = "pearson") -> dict:
    matrix = correlation_matrix(df, [column1, column2], method)
    return {"method": method, "coefficient": float(matrix.iloc[0, 1])}
