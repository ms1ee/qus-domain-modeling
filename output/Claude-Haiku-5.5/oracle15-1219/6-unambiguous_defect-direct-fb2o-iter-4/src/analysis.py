"""统计分析模块：类型识别、异常值检测、Z-score 标准化、描述性统计、频数分布与相关分析。

本模块不依赖包内的其他模块，可以作为顶层模块直接导入。
"""
from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd

DEFAULT_IQR_MULTIPLIER = 1.5
DEFAULT_ZSCORE_THRESHOLD = 3.0

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"

TYPE_LABELS = {NUMERICAL: "数值型", CATEGORICAL: "分类型", DATE: "日期型"}


def _check_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")


def _to_py(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    return value


def infer_column_type(series: pd.Series) -> str:
    """识别字段类型：numerical（数值型）、categorical（分类型）、date（日期型）。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    sample = non_null.head(300)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return NUMERICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.95:
        return DATE
    return CATEGORICAL


def numeric_series(df: pd.DataFrame, column: Any) -> pd.Series:
    """返回 float 类型的数值序列；若字段无法转换为数值则抛出 ValueError。"""
    _check_column(df, column)
    s = df[column]
    if pd.api.types.is_bool_dtype(s):
        raise ValueError(f"字段“{column}”为布尔型，不是数值型字段。")
    if pd.api.types.is_numeric_dtype(s):
        return s.astype(float)
    coerced = pd.to_numeric(s, errors="coerce")
    total_valid = int(s.notna().sum())
    converted = int(coerced.notna().sum())
    if total_valid > 0 and converted < total_valid:
        raise ValueError(f"字段“{column}”包含无法转换为数值的内容，不是数值型字段。")
    return coerced.astype(float)


def numeric_columns(df: pd.DataFrame) -> list[Any]:
    """返回所有数值型字段名。"""
    return [c for c in df.columns if infer_column_type(df[c]) == NUMERICAL]


def iqr_bounds(df: pd.DataFrame, column: Any,
               multiplier: float = DEFAULT_IQR_MULTIPLIER) -> tuple[float, float]:
    """返回 IQR 方法的下界与上界：[Q1 - k*IQR, Q3 + k*IQR]。"""
    values = numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效数值，无法计算 IQR。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - multiplier * iqr, q3 + multiplier * iqr


def _mean_std(values: pd.Series) -> tuple[float, float]:
    mean = float(values.mean())
    std = float(values.std(ddof=1)) if values.count() > 1 else 0.0
    if not np.isfinite(std):
        std = 0.0
    return mean, std


def outlier_bounds(df: pd.DataFrame, column: Any, rule: str = "iqr",
                   threshold: float | None = None) -> tuple[float, float]:
    """根据规则（iqr 或 zscore）返回异常值判定的下界与上界。"""
    if rule == "iqr":
        k = DEFAULT_IQR_MULTIPLIER if threshold is None else threshold
        return iqr_bounds(df, column, k)
    if rule == "zscore":
        t = DEFAULT_ZSCORE_THRESHOLD if threshold is None else threshold
        values = numeric_series(df, column).dropna()
        if values.empty:
            raise ValueError(f"字段“{column}”没有有效数值，无法计算 Z-score。")
        mean, std = _mean_std(values)
        return mean - t * std, mean + t * std
    raise ValueError(f"不支持的异常值判定规则：{rule}")


def outlier_mask(df: pd.DataFrame, column: Any, rule: str = "iqr",
                 threshold: float | None = None) -> np.ndarray:
    """返回布尔数组：True 表示该行为异常值。"""
    lower, upper = outlier_bounds(df, column, rule, threshold)
    values = numeric_series(df, column).to_numpy()
    with np.errstate(invalid="ignore"):
        return (values < lower) | (values > upper)


def detect_outliers_iqr(df: pd.DataFrame, column: Any) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的行。"""
    mask = outlier_mask(df, column, "iqr")
    return df[mask]


def zscore_normalize(df: pd.DataFrame, column: Any,
                     threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> pd.DataFrame:
    """Z-score 标准化：新增标准化列与超过阈值的异常标记列。"""
    values = numeric_series(df, column)
    clean = values.dropna()
    if clean.empty:
        raise ValueError(f"字段“{column}”没有有效数值，无法进行 Z-score 标准化。")
    mean, std = _mean_std(clean)
    if std > 0:
        z = (values - mean) / std
    else:
        z = values * 0.0
    out = df.copy()
    out[f"{column}_zscore"] = z.to_numpy()
    out[f"{column}_zscore_outlier"] = (z.abs() > threshold).to_numpy()
    return out


def handle_outliers(df: pd.DataFrame, column: Any, rule: str = "iqr",
                    method: str = "mark", threshold: float | None = None) -> pd.DataFrame:
    """异常值处理。method: mark（标记）、nan（替换为缺失值）、clip（截断到边界）、median（替换为中位数）。"""
    out = df.copy()
    mask = outlier_mask(df, column, rule, threshold)
    if method == "mark":
        out[f"{column}_is_outlier"] = mask
        return out
    values = numeric_series(df, column).to_numpy(copy=True)
    if method == "nan":
        values[mask] = np.nan
    elif method == "median":
        median = float(np.nanmedian(values))
        values[mask] = median
    elif method == "clip":
        lower, upper = outlier_bounds(df, column, rule, threshold)
        values = np.clip(values, lower, upper)
    else:
        raise ValueError(f"不支持的异常值处理方式：{method}")
    out[column] = values
    return out


def get_descriptive_stats(df: pd.DataFrame, column: Any) -> dict:
    """描述性统计。

    数值型返回：mean, median, std（样本标准差）, range, quartiles（{"25%", "75%"}）。
    分类型返回：counts, frequencies（比率）, mode（唯一众数时为该值；存在并列众数时为列表）,
                unique_count。
    日期型在分类型结果基础上额外返回 min、max。
    """
    _check_column(df, column)
    col_type = infer_column_type(df[column])
    if col_type == NUMERICAL:
        values = numeric_series(df, column).dropna()
        if values.empty:
            nan = float("nan")
            return {"mean": nan, "median": nan, "std": nan, "range": nan,
                    "quartiles": {"25%": nan, "75%": nan}}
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
    raw = df[column].dropna()
    total = int(len(raw))
    value_counts = raw.value_counts(dropna=True)
    counts = {_to_py(k): int(v) for k, v in value_counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    modes = [_to_py(x) for x in raw.mode(dropna=True).tolist()]
    mode_value: Any = modes[0] if len(modes) == 1 else modes
    result: dict[str, Any] = {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(raw.nunique(dropna=True)),
    }
    if col_type == DATE:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(raw, errors="coerce").dropna()
        result["min"] = parsed.min() if not parsed.empty else None
        result["max"] = parsed.max() if not parsed.empty else None
    return result


def frequency_distribution(df: pd.DataFrame, column: Any, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """数值字段频数分布表。method: width（等宽分箱）或 frequency（等频分箱）。"""
    values = numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效数值，无法生成频数分布。")
    if bins < 1:
        raise ValueError("分组数必须为正整数。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    counts_arr = counts.to_numpy()
    total = int(counts_arr.sum())
    freq = counts_arr / total if total else np.zeros(len(counts_arr))
    cum_count = np.cumsum(counts_arr)
    cum_freq = cum_count / total if total else np.zeros(len(counts_arr))
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts_arr.astype(int),
        "频率": freq,
        "累计频数": cum_count.astype(int),
        "累计频率": cum_freq,
    })


def correlation_matrix(df: pd.DataFrame, columns: list[Any],
                       method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    cols = list(columns)
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    data = pd.DataFrame({str(c): numeric_series(df, c).to_numpy() for c in cols})
    corr = data.corr(method=method)
    corr.index = cols
    corr.columns = cols
    return corr
