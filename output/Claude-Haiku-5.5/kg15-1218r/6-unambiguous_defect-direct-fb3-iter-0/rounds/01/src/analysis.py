"""统计分析模块：异常值检测（IQR）、Z-score 标准化、描述性统计、频数分布与相关分析。"""
import numpy as np
import pandas as pd
from pandas.api import types as ptypes


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def _is_numeric(series: pd.Series) -> bool:
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _numeric_values(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    series = df[column]
    if not _is_numeric(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段")
    values = series.dropna().astype(float)
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值")
    return values


def _to_python(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, AttributeError):
            return value
    return value


# ---------------------------------------------------------------------------
# 异常值检测
# ---------------------------------------------------------------------------

def iqr_bounds(df: pd.DataFrame, column: str, k: float = 1.5) -> dict:
    """计算 IQR 边界：下界 = Q1 - k*IQR，上界 = Q3 + k*IQR。"""
    values = _numeric_values(df, column)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return {
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower": q1 - k * iqr,
        "upper": q3 + k * iqr,
    }


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常行。"""
    bounds = iqr_bounds(df, column)
    series = df[column].astype(float)
    mask = (series < bounds["lower"]) | (series > bounds["upper"])
    return df[mask.fillna(False).astype(bool)].copy()


def mark_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """新增布尔标记列，标识 IQR 异常值。"""
    bounds = iqr_bounds(df, column)
    result = df.copy()
    series = result[column].astype(float)
    flag = (series < bounds["lower"]) | (series > bounds["upper"])
    result[f"{column}_IQR异常"] = flag.fillna(False).astype(bool)
    return result


def replace_outliers_iqr(df: pd.DataFrame, column: str, method: str = "clip") -> pd.DataFrame:
    """处理 IQR 异常值：clip(截断到边界)、median(替换为中位数)、nan(替换为缺失值)。"""
    bounds = iqr_bounds(df, column)
    result = df.copy()
    series = result[column].astype(float)
    mask = ((series < bounds["lower"]) | (series > bounds["upper"])).fillna(False).astype(bool)
    if method == "clip":
        result[column] = series.clip(bounds["lower"], bounds["upper"])
    elif method == "median":
        median = float(series.dropna().median())
        result[column] = series.where(~mask, median)
    elif method == "nan":
        result[column] = series.where(~mask, np.nan)
    else:
        raise ValueError(f"不支持的异常值处理方式: {method}")
    return result


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """Z-score 标准化：新增 Z 分数列与超过阈值的异常标记列。"""
    values = _numeric_values(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0")
    mean = float(values.mean())
    std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    result = df.copy()
    series = result[column].astype(float)
    if std == 0 or np.isnan(std):
        z = pd.Series(0.0, index=result.index)
        z[series.isna()] = np.nan
    else:
        z = (series - mean) / std
    result[f"{column}_Z分数"] = z
    result[f"{column}_Z异常"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result


# ---------------------------------------------------------------------------
# 描述性统计
# ---------------------------------------------------------------------------

def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """数值字段返回 mean/median/std/range/quartiles；
    分类字段返回 counts/frequencies/mode/unique_count。
    mode 为出现频数最高的单个取值（频数并列时取首次出现的取值）。"""
    _check_column(df, column)
    series = df[column]
    if _is_numeric(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值")
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    values = series.dropna()
    counts = values.value_counts()
    total = int(counts.sum())
    counts_dict = {_to_python(k): int(v) for k, v in counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}

    if counts.empty:
        mode_value = None
    else:
        max_count = int(counts.max())
        mode_value = None
        for candidate in values.unique():
            if int(counts[candidate]) == max_count:
                mode_value = _to_python(candidate)
                break

    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(counts.shape[0]),
    }


# ---------------------------------------------------------------------------
# 数据分布与相关分析
# ---------------------------------------------------------------------------

def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """数值字段频数分布表。method: width(等宽分箱) / frequency(等频分箱)。"""
    values = _numeric_values(df, column)
    if bins < 1:
        raise ValueError("分箱数必须大于 0")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式: {method}")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "频数": int(count),
            "频率(%)": round(int(count) / total * 100, 2) if total else 0.0,
            "累计频数": cumulative,
            "累计频率(%)": round(cumulative / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间", "频数", "频率(%)", "累计频数", "累计频率(%)"])


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if len(columns) < 2:
        raise ValueError("相关分析至少需要两个数值字段")
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法: {method}")
    for col in columns:
        _numeric_values(df, col)
    return df[columns].astype(float).corr(method=method)
