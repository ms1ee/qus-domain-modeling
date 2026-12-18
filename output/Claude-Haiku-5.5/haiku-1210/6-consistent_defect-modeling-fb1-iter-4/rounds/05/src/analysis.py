"""统计分析模块：字段类型识别、描述性统计、频数分布、相关分析与异常值检测。"""

import warnings

import pandas as pd

CATEGORY_THRESHOLD = 10
NUMERICAL = "numerical"
TEXT = "text"
DATE = "date"
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")


def to_numeric_series(series):
    """将序列安全地转换为数值类型，无法转换的值变为 NaN。"""
    return pd.to_numeric(series, errors="coerce")


def _native(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    return value.item() if hasattr(value, "item") else value


def infer_data_type(series):
    """识别字段数据类型，返回 numerical / text / date。"""
    values = series.dropna()
    if values.empty:
        return TEXT
    if pd.api.types.is_bool_dtype(values):
        return TEXT
    if pd.api.types.is_numeric_dtype(values):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(values):
        return DATE
    if to_numeric_series(values).notna().mean() >= 0.95:
        return NUMERICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(values.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.95:
        return DATE
    return TEXT


def ensure_numerical_column(df, column):
    """确认字段存在且可作为数值字段处理：数值类型，或包含可转换为数值的取值。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return
    if infer_data_type(series) == NUMERICAL:
        return
    if to_numeric_series(series.dropna()).notna().any():
        return
    raise ValueError(f"字段“{column}”不是数值字段")


def numerical_columns(df):
    """返回所有数值字段名称列表。"""
    return [col for col in df.columns if infer_data_type(df[col]) == NUMERICAL]


def get_field_metadata(df):
    """解析字段元数据：字段名、数据类型、缺失比例、唯一值数量、是否分类字段。"""
    total = len(df)
    metadata = []
    for col in df.columns:
        series = df[col]
        data_type = infer_data_type(series)
        distinct = int(series.dropna().nunique())
        missing_ratio = float(series.isna().mean()) if total else 0.0
        is_categorical = data_type == NUMERICAL and distinct <= CATEGORY_THRESHOLD
        metadata.append({
            "name": col,
            "dataType": data_type,
            "missingRatio": missing_ratio,
            "distinctCount": distinct,
            "isCategorical": bool(is_categorical),
        })
    return metadata


def compute_iqr_bounds(df, column):
    """计算IQR边界，返回 (Q1, Q3, 下界, 上界)。"""
    numeric = to_numeric_series(df[column]).dropna()
    if numeric.empty:
        raise ValueError(f"字段“{column}”没有有效的数值数据")
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用IQR算法识别数值字段异常值，返回异常值所在的行。"""
    ensure_numerical_column(df, column)
    _, _, lower, upper = compute_iqr_bounds(df, column)
    numeric = to_numeric_series(df[column])
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段（唯一值超过10个）返回 mean、median、std、range、quartiles；
    其余字段（分类字段/文本字段）返回 counts、frequencies、mode、unique_count。
    counts 与 frequencies 的键为字段的原始取值；mode 为字符串。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    distinct = int(series.dropna().nunique())
    if infer_data_type(series) == NUMERICAL and distinct > CATEGORY_THRESHOLD:
        values = to_numeric_series(series).dropna()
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
    counts_series = values.value_counts()
    total = int(counts_series.sum())
    counts = {_native(key): int(val) for key, val in counts_series.items()}
    frequencies = {key: (val / total if total else 0.0) for key, val in counts.items()}
    mode = str(next(iter(counts))) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def build_frequency_distribution(df, column, method="equal_width", bin_count=10):
    """生成数值字段频数分布表，支持等宽(equal_width)与等频(equal_frequency)分箱。"""
    if method not in BINNING_METHODS:
        raise ValueError("分箱方法必须为 equal_width 或 equal_frequency")
    if not isinstance(bin_count, int) or not 2 <= bin_count <= 100:
        raise ValueError("分箱数量必须为 2 到 100 之间的整数")
    ensure_numerical_column(df, column)
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效的数值数据")
    if method == "equal_width":
        categories = pd.cut(values, bins=bin_count, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bin_count, duplicates="drop")
    counts = categories.value_counts(sort=False)
    return [
        {"lowerBound": float(interval.left), "upperBound": float(interval.right), "count": int(count)}
        for interval, count in counts.items()
    ]


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman")
    if len(columns) < 2:
        raise ValueError("相关分析至少需要两个数值字段")
    for col in columns:
        ensure_numerical_column(df, col)
    data = pd.DataFrame({col: to_numeric_series(df[col]) for col in columns})
    return data.corr(method=method)
