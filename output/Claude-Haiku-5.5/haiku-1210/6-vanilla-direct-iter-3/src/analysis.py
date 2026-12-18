"""统计分析模块：描述统计、频数分布、相关系数与 IQR 异常值检测。"""
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

NUMERIC_RATIO_THRESHOLD = 0.95


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def is_numeric_series(series):
    """判断序列是否为数值型（数值 dtype，或绝大多数值可转换为数字的对象列）。"""
    if is_bool_dtype(series):
        return False
    if is_numeric_dtype(series):
        return True
    values = series.dropna()
    if values.empty:
        return False
    try:
        converted = pd.to_numeric(values, errors="coerce")
    except (TypeError, ValueError):
        return False
    return bool(converted.notna().mean() >= NUMERIC_RATIO_THRESHOLD)


def is_numeric_column(df, column):
    """判断 DataFrame 中指定字段是否为数值型。"""
    _check_column(df, column)
    return is_numeric_series(df[column])


def _numeric_values(df, column):
    _check_column(df, column)
    if not is_numeric_column(df, column):
        raise ValueError(f"字段 {column} 不是数值型字段")
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(series):
    """返回 IQR 方法的下界与上界（Q1 - 1.5*IQR, Q3 + 1.5*IQR）。"""
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    q1 = numeric.quantile(0.25)
    q3 = numeric.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    values = _numeric_values(df, column)
    lower, upper = iqr_bounds(values)
    mask = (values < lower) | (values > upper)
    return df[mask.fillna(False).astype(bool)].copy()


def get_descriptive_stats(df, column):
    """
    计算描述统计。
    数值型字段返回 keys: mean, median, std, range, quartiles({"25%", "75%"})；
    分类型字段返回 keys: counts, frequencies, mode, unique_count。
    """
    _check_column(df, column)
    if is_numeric_column(df, column):
        values = pd.to_numeric(df[column], errors="coerce").dropna().astype(float)
        if values.empty:
            return {
                "mean": float("nan"),
                "median": float("nan"),
                "std": float("nan"),
                "range": float("nan"),
                "quartiles": {"25%": float("nan"), "75%": float("nan")},
            }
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

    values = df[column].dropna()
    total = len(values)
    counts_series = values.astype(str).value_counts()
    counts = {str(key): int(value) for key, value in counts_series.items()}
    frequencies = {key: (value / total) for key, value in counts.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。method: width=等宽分箱, freq=等频分箱。"""
    values = _numeric_values(df, column).dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效的数值数据")
    if bins < 2:
        raise ValueError("分箱数必须不小于 2")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "freq":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须为 width（等宽）或 freq（等频）")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率"] = (result["频数"] / total).round(4)
    result["累计频数"] = result["频数"].cumsum()
    result["累计频率"] = (result["累计频数"] / total).round(4)
    return result


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵。method: pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman")
    if len(columns) < 2:
        raise ValueError("请至少选择两个数值字段")
    frame = pd.DataFrame(index=df.index)
    for column in columns:
        frame[column] = _numeric_values(df, column)
    return frame.corr(method=method).round(4)
