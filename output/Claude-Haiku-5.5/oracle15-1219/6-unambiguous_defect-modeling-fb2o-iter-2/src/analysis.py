"""异常值检测、标准化与统计分析模块。"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import pandas as pd


def _ensure_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _coerce_numeric(series: pd.Series) -> Optional[pd.Series]:
    """若字段为数值型（或绝大部分可转换为数值），返回浮点序列，否则返回 None。"""
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    non_null = series.dropna()
    if non_null.empty:
        return None
    converted = pd.to_numeric(non_null, errors="coerce")
    if converted.notna().mean() >= 0.95:
        return pd.to_numeric(series, errors="coerce").astype(float)
    return None


def _numeric_column(df: pd.DataFrame, column: str) -> pd.Series:
    _ensure_column(df, column)
    numeric = _coerce_numeric(df[column])
    if numeric is None:
        raise ValueError(f"字段 {column} 不是数值型字段")
    return numeric


def get_outlier_bounds(df: pd.DataFrame, column: str, method: str = "iqr",
                       threshold: Optional[float] = None) -> Tuple[float, float]:
    """计算异常值判定的下界与上界。

    iqr：Q1 - k*IQR 与 Q3 + k*IQR（默认 k=1.5）；
    zscore：mean ± t*std（样本标准差，默认 t=3）。
    """
    values = _numeric_column(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    if method == "iqr":
        k = 1.5 if threshold is None else float(threshold)
        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        iqr = q3 - q1
        return float(q1 - k * iqr), float(q3 + k * iqr)
    if method == "zscore":
        t = 3.0 if threshold is None else float(threshold)
        mean = values.mean()
        std = values.std(ddof=1)
        if pd.isna(std) or std == 0:
            return float(mean), float(mean)
        return float(mean - t * std), float(mean + t * std)
    raise ValueError(f"不支持的异常值检测方法：{method}")


def detect_outlier_mask(df: pd.DataFrame, column: str, method: str = "iqr",
                        threshold: Optional[float] = None) -> pd.Series:
    """返回布尔序列，标识异常值行。"""
    series = _numeric_column(df, column)
    lower, upper = get_outlier_bounds(df, column, method, threshold)
    mask = (series < lower) | (series > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    mask = detect_outlier_mask(df, column, method="iqr")
    return df.loc[mask].copy()


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """使用 Z-score 阈值识别异常值，返回异常值所在的行。"""
    mask = detect_outlier_mask(df, column, method="zscore", threshold=threshold)
    return df.loc[mask].copy()


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score 标准化：(x - 均值) / 样本标准差。标准差为 0 时结果为 0。"""
    series = _numeric_column(df, column)
    mean = series.mean()
    std = series.std(ddof=1)
    if pd.isna(std) or std == 0:
        return (series * 0.0).rename(f"{column}_zscore")
    return ((series - mean) / std).rename(f"{column}_zscore")


def handle_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                    handling: str = "mark", threshold: Optional[float] = None) -> pd.DataFrame:
    """异常值处理。

    handling：
      mark    - 新增“{字段}_是否异常”标记列；
      delete  - 删除异常记录；
      replace - 将异常值替换为对应的边界值。
    """
    mask = detect_outlier_mask(df, column, method, threshold)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_是否异常"] = mask.values
    elif handling == "delete":
        result = result.loc[~mask.values].reset_index(drop=True)
    elif handling == "replace":
        lower, upper = get_outlier_bounds(df, column, method, threshold)
        series = _numeric_column(df, column)
        result[column] = series.clip(lower=lower, upper=upper)
    else:
        raise ValueError(f"不支持的异常值处理方式：{handling}")
    return result


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段返回：mean、median、std（样本标准差）、range、quartiles({"25%", "75%"})。
    分类字段返回：
      counts        - {取值: 频数}
      frequencies   - {取值: 频率（比例，0~1）}
      mode          - 众数：唯一众数时为该取值；存在并列众数时为众数列表
      unique_count  - 唯一值数量（不含缺失值）
    """
    _ensure_column(df, column)
    series = df[column]
    numeric = _coerce_numeric(series)
    if numeric is not None:
        values = numeric.dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值")
        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": float(q1), "75%": float(q3)},
        }

    values = series.dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效取值")
    counts = values.value_counts(dropna=True)
    total = int(counts.sum())
    unique_count = int(counts.shape[0])

    count_dict: Dict = {}
    freq_dict: Dict = {}
    for key, count in counts.items():
        key_py = key.item() if hasattr(key, "item") else key
        count_dict[key_py] = int(count)
        freq_dict[key_py] = float(count) / total

    max_count = counts.max()
    modes = [(k.item() if hasattr(k, "item") else k) for k in counts[counts == max_count].index]
    mode_value = modes[0] if len(modes) == 1 else modes

    return {
        "counts": count_dict,
        "frequencies": freq_dict,
        "mode": mode_value,
        "unique_count": unique_count,
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "width",
                           bin_count: int = 10) -> pd.DataFrame:
    """数值字段频数分布表。method：width（等宽分箱）或 frequency（等频分箱）。"""
    if bin_count < 1:
        raise ValueError("分箱数量必须为正整数")
    values = _numeric_column(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    if method == "width":
        categories = pd.cut(values, bins=bin_count, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bin_count, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = len(values)
    rows: List[dict] = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": float(count) / total if total else 0.0,
        })
    return pd.DataFrame(rows)


def calculate_correlation(df: pd.DataFrame, column_a: str, column_b: str,
                          method: str = "pearson") -> float:
    """计算两个数值字段之间的相关系数（pearson / spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    series_a = _numeric_column(df, column_a)
    series_b = _numeric_column(df, column_b)
    pair = pd.DataFrame({"a": series_a, "b": series_b}).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本不足（至少需要 3 条完整记录）")
    coef = pair["a"].corr(pair["b"], method=method)
    if pd.isna(coef):
        raise ValueError("无法计算相关系数（字段可能为常数）")
    return float(coef)


def correlation_matrix(df: pd.DataFrame, columns: List[str], method: str = "pearson") -> pd.DataFrame:
    """计算多个数值字段之间的相关系数矩阵。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("相关系数矩阵至少需要两个数值字段")
    data: Dict[str, pd.Series] = {col: _numeric_column(df, col) for col in columns}
    return pd.DataFrame(data).corr(method=method)
