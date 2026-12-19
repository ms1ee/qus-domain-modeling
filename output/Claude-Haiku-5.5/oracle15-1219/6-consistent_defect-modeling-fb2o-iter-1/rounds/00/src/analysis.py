"""统计分析模块：IQR异常值检测、Z-score标准化、描述性统计、频数分布与相关性分析。"""
import numpy as np
import pandas as pd

from data_io import CATEGORY_MAX_DISTINCT, classify_field, is_blank_series, to_numeric_series

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equalWidth", "equalFrequency")


def _require_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _numeric_series(df: pd.DataFrame, column) -> pd.Series:
    _require_column(df, column)
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效的数值。")
    return values


def _check_method(method: str) -> str:
    lowered = str(method).lower()
    if lowered not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    return lowered


def get_iqr_bounds(df, column):
    """计算IQR上下界：[Q1 - 1.5*IQR, Q3 + 1.5*IQR]。"""
    values = _numeric_series(df, column)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """使用IQR算法识别数值字段异常值，返回异常记录行。"""
    lower, upper = get_iqr_bounds(df, column)
    numeric = to_numeric_series(df[column])
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def mark_outliers_iqr(df, column, action="mark"):
    """异常值处理：mark 新增标记列；replace 将异常值替换为IQR边界值。"""
    if action not in ("mark", "replace"):
        raise ValueError("异常值处理方式必须为 mark 或 replace。")
    lower, upper = get_iqr_bounds(df, column)
    numeric = to_numeric_series(df[column])
    result = df.copy()
    if action == "mark":
        flag = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
        result[f"{column}_outlier"] = flag
    else:
        result[column] = numeric.clip(lower=lower, upper=upper)
    return result


def zscore_normalize(df, column, threshold):
    """Z-score标准化：新增标准化列与超过阈值的异常标记列。"""
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    _require_column(df, column)
    values = to_numeric_series(df[column])
    valid = values.dropna()
    if len(valid) < 2:
        raise ValueError("有效数值不足2条，无法进行Z-score标准化。")
    mean = valid.mean()
    std = valid.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0，无法进行Z-score标准化。")
    z_values = (values - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = z_values
    result[f"{column}_zscore_outlier"] = (z_values.abs() > threshold).fillna(False).astype(bool)
    return result


def _label(value) -> str:
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value).strip()


def _numerical_stats(numeric: pd.Series) -> dict:
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    std = float(numeric.std(ddof=1)) if len(numeric) > 1 else 0.0
    return {
        "mean": float(numeric.mean()),
        "median": float(numeric.median()),
        "std": std,
        "range": float(numeric.max() - numeric.min()),
        "quartiles": {"25%": q1, "75%": q3},
    }


def _categorical_stats(values: pd.Series) -> dict:
    present = values[~is_blank_series(values)]
    labels = present.map(_label)
    counts = labels.value_counts()
    total = int(counts.sum())
    count_dict = {str(key): int(value) for key, value in counts.items()}
    frequency_dict = {key: (value / total if total else 0.0) for key, value in count_dict.items()}
    mode = str(counts.index[0]) if not counts.empty else None
    return {
        "counts": count_dict,
        "frequencies": frequency_dict,
        "mode": mode,
        "unique_count": len(count_dict),
    }


def get_descriptive_stats(df, column) -> dict:
    """描述性统计。

    数值字段（唯一值数量 > 10）返回 mean/median/std/range/quartiles；
    其他字段（分类数值字段、文本字段、日期字段）返回 counts/frequencies/mode/unique_count。
    """
    _require_column(df, column)
    series = df[column]
    if classify_field(series) == "numerical":
        numeric = to_numeric_series(series).dropna()
        if numeric.nunique() > CATEGORY_MAX_DISTINCT:
            return _numerical_stats(numeric)
        return _categorical_stats(numeric)
    return _categorical_stats(series)


def frequency_distribution(df, column, method="equalWidth", bin_count=5) -> pd.DataFrame:
    """数值字段频数分布表，支持等宽（equalWidth）与等频（equalFrequency）分箱。"""
    if method not in BINNING_METHODS:
        raise ValueError("分箱方法必须为 equalWidth 或 equalFrequency。")
    if bin_count < 2:
        raise ValueError("分箱数必须不小于2。")
    values = _numeric_series(df, column)
    if method == "equalWidth":
        categories = pd.cut(values, bins=bin_count)
    else:
        categories = pd.qcut(values, q=bin_count, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(len(values))
    rows = []
    for interval, count in counts.items():
        rows.append({
            "下界": float(interval.left),
            "上界": float(interval.right),
            "频数": int(count),
            "频率": float(count) / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["下界", "上界", "频数", "频率"])


def calculate_correlation(df, column_a, column_b, method="pearson") -> float:
    """计算两个数值字段的相关系数（Pearson 或 Spearman）。"""
    chosen = _check_method(method)
    _require_column(df, column_a)
    _require_column(df, column_b)
    pair = pd.DataFrame({
        "a": to_numeric_series(df[column_a]),
        "b": to_numeric_series(df[column_b]),
    }).dropna()
    if len(pair) < 3:
        raise ValueError("有效成对数据不足3条，无法计算相关系数。")
    value = pair["a"].corr(pair["b"], method=chosen)
    if pd.isna(value):
        raise ValueError("相关系数无法计算（字段可能为常数）。")
    return float(value)


def correlation_matrix(df, columns, method="pearson") -> pd.DataFrame:
    """计算多个数值字段之间的相关系数矩阵。"""
    chosen = _check_method(method)
    for column in columns:
        _require_column(df, column)
    frame = pd.DataFrame({column: to_numeric_series(df[column]) for column in columns})
    return frame.corr(method=chosen)
