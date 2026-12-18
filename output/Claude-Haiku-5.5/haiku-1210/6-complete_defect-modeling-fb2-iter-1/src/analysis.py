"""统计分析模块：字段类型识别、异常值检测、描述性统计、频数分布与相关系数。"""
import warnings

import pandas as pd

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"


def _ensure_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def _to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def detect_field_type(series: pd.Series) -> str:
    """识别字段类型：numerical（数值型）、date（日期型）、categorical（分类型）。"""
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if _to_numeric(non_null).notna().mean() >= 0.95:
        return NUMERICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(non_null, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return DATE
    return CATEGORICAL


def iqr_bounds(df: pd.DataFrame, column) -> tuple:
    """计算 IQR 方法的下界与上界（Q1 - 1.5*IQR，Q3 + 1.5*IQR）。"""
    _ensure_column(df, column)
    values = _to_numeric(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效的数值数据")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    lower, upper = iqr_bounds(df, column)
    numeric = _to_numeric(df[column])
    mask = (numeric < lower) | (numeric > upper)
    return df[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column) -> dict:
    """数值字段返回均值、中位数、标准差、极差、四分位数；分类字段返回频数、频率、众数、唯一值数量。"""
    _ensure_column(df, column)
    if detect_field_type(df[column]) == NUMERICAL:
        values = _to_numeric(df[column]).dropna()
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效的数值数据")
        std = values.std()
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": 0.0 if pd.isna(std) else float(std),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    values = df[column].dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据")
    counts = values.astype(str).value_counts()
    total = int(counts.sum())
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(counts.size),
    }


def get_numeric_values(df: pd.DataFrame, column) -> pd.Series:
    _ensure_column(df, column)
    return _to_numeric(df[column]).dropna()


def frequency_distribution(df: pd.DataFrame, column, method: str = "equal_width", bins: int = 10) -> pd.DataFrame:
    """数值字段频数分布表，支持等宽分箱（equal_width）与等频分箱（equal_frequency）。"""
    values = get_numeric_values(df, column)
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效的数值数据")
    if bins < 1:
        raise ValueError("分箱数量必须为正整数")
    if method == "equal_width":
        binned = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        binned = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法仅支持 equal_width 或 equal_frequency")
    counts = binned.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下界": float(interval.left),
            "区间上界": float(interval.right),
            "频数": int(count),
            "频率": float(count) / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间下界", "区间上界", "频数", "频率"])


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段计算相关系数")
    for column in columns:
        _ensure_column(df, column)
        if detect_field_type(df[column]) != NUMERICAL:
            raise ValueError(f"字段 '{column}' 不是数值型字段")
    numeric = pd.DataFrame({column: _to_numeric(df[column]) for column in columns})
    return numeric.corr(method=method)
