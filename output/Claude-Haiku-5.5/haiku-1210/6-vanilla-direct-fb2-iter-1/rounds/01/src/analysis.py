"""统计分析模块：描述性统计、IQR异常值检测、频数分布与相关系数。"""
import numpy as np
import pandas as pd

try:
    from .utils import AppError
except ImportError:  # 作为顶层模块导入时（src 目录位于 sys.path 中）
    try:
        from utils import AppError
    except ImportError:
        class AppError(ValueError):
            """可预期的业务错误。"""


def _check_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise AppError(f"字段不存在：{column}")


def _py(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if isinstance(value, np.generic) else value


def to_numeric_series(series: pd.Series, name: str = "字段") -> pd.Series:
    """将序列转换为浮点数序列；无法转换时给出中文错误。"""
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    converted = pd.to_numeric(series, errors="coerce")
    if series.notna().sum() > 0 and converted.notna().sum() == 0:
        raise AppError(f"字段“{name}”不是数值型，无法计算。")
    return converted.astype(float)


def iqr_bounds(values: pd.Series) -> tuple:
    """根据四分位距计算异常值上下界：[Q1-1.5*IQR, Q3+1.5*IQR]。"""
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的行。"""
    _check_column(df, column)
    series = to_numeric_series(df[column], str(column))
    valid = series.dropna()
    if valid.empty:
        return df.iloc[0:0].copy()
    low, high = iqr_bounds(valid)
    mask = series.notna() & ((series < low) | (series > high))
    return df[mask.to_numpy()].copy()


def get_descriptive_stats(df: pd.DataFrame, column) -> dict:
    """描述性统计。

    数值字段返回键：mean, median, std, range, quartiles（含 "25%"、"75%"）。
    分类字段返回键：counts, frequencies, mode, unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = to_numeric_series(series, str(column)).dropna()
        if values.empty:
            return {
                "mean": None,
                "median": None,
                "std": None,
                "range": None,
                "quartiles": {"25%": None, "75%": None},
            }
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

    valid = series.dropna()
    counts = valid.value_counts(dropna=True)
    total = int(counts.sum())
    counts_dict = {_py(k): int(v) for k, v in counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    mode = _py(counts.index[0]) if len(counts) else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """数值字段频数分布表。method: width（等宽分箱）或 freq（等频分箱）。"""
    _check_column(df, column)
    if method not in ("width", "freq"):
        raise AppError("分箱方式仅支持 width（等宽）或 freq（等频）。")
    if not isinstance(bins, int) or bins < 1:
        raise AppError("分箱数量必须为正整数。")
    values = to_numeric_series(df[column], str(column)).dropna()
    if values.empty:
        raise AppError("该字段没有有效数值，无法生成频数分布。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    freq_count = counts.astype(int).to_numpy()
    total = int(freq_count.sum())
    rate = freq_count / total * 100 if total else np.zeros(len(freq_count))
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": freq_count,
        "频率(%)": np.round(rate, 2),
        "累计频数": np.cumsum(freq_count),
        "累计频率(%)": np.round(np.cumsum(rate), 2),
    })


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise AppError("相关系数方法仅支持 pearson 或 spearman。")
    if len(columns) < 2:
        raise AppError("相关系数计算至少需要选择两个数值字段。")
    data = {}
    for col in columns:
        _check_column(df, col)
        data[str(col)] = to_numeric_series(df[col], str(col))
    frame = pd.DataFrame(data)
    return frame.corr(method=method).round(4)
