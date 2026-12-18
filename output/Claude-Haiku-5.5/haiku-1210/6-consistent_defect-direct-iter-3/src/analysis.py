"""统计分析模块：IQR 异常值检测、描述性统计、频数分布与相关系数分析。"""
import pandas as pd
from pandas.api import types as ptypes

CATEGORY_THRESHOLD = 10
IQR_MULTIPLIER = 1.5


def _is_numeric(series):
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def ensure_numeric(df, column):
    """校验字段存在且为数值型，否则抛出异常。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if not _is_numeric(df[column]):
        raise ValueError(f"字段“{column}”不是数值型字段。")


def numeric_columns(df):
    """返回 DataFrame 中所有数值型字段名。"""
    return [c for c in df.columns if _is_numeric(df[c])]


def is_numerical_field(series):
    """数值字段且不同取值数量超过 10 时视为数值型分析字段，否则视为分类字段。"""
    return _is_numeric(series) and series.dropna().nunique() > CATEGORY_THRESHOLD


def iqr_bounds(series):
    """返回 (下界, 上界, Q1, Q3, IQR)。"""
    values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    lower = q1 - IQR_MULTIPLIER * iqr
    upper = q3 + IQR_MULTIPLIER * iqr
    return lower, upper, q1, q3, iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的记录（DataFrame）。"""
    ensure_numeric(df, column)
    lower, upper, _, _, _ = iqr_bounds(df[column])
    series = df[column]
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def _to_py(value):
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, TypeError):
            return value
    return value


def get_descriptive_stats(df, column):
    """
    描述性统计。
    数值字段返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类字段返回: counts, frequencies, mode, unique_count
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if is_numerical_field(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有有效数据。")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    non_null = series.dropna()
    total = len(non_null)
    value_counts = non_null.value_counts(sort=True)
    counts = {_to_py(k): int(v) for k, v in value_counts.items()}
    frequencies = {_to_py(k): (int(v) / total if total else 0.0) for k, v in value_counts.items()}
    modes = non_null.mode()
    mode = _to_py(modes.iloc[0]) if not modes.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布。method: width（等宽分箱）或 frequency（等频分箱）。"""
    ensure_numeric(df, column)
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数据。")
    if method == "width":
        cats = pd.cut(values, bins=bins)
    elif method == "frequency":
        cats = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须为 width（等宽）或 frequency（等频）。")
    grouped = cats.value_counts().sort_index()
    total = len(values)
    rows = []
    for interval, count in grouped.items():
        rows.append({
            "区间": str(interval),
            "下限": float(interval.left),
            "上限": float(interval.right),
            "频数": int(count),
            "频率": count / total if total else 0.0,
        })
    result = pd.DataFrame(rows)
    result["累计频率"] = result["频率"].cumsum()
    return result


def correlation(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵。method: pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要两个数值字段。")
    for col in columns:
        ensure_numeric(df, col)
    return df[list(columns)].astype(float).corr(method=method)
