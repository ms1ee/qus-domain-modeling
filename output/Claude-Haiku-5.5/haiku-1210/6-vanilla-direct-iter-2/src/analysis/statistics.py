"""描述性统计、字段类型识别、频数分布与相关系数计算。"""

import warnings

import pandas as pd

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"

_NUMERIC_RATIO_THRESHOLD = 0.9
_DATE_RATIO_THRESHOLD = 0.9


def _safe_to_datetime(values):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(values, errors="coerce", format="mixed")
        except (TypeError, ValueError, OverflowError):
            return pd.to_datetime(values, errors="coerce")


def detect_field_type(series):
    """识别字段类型：numerical（数值）、categorical（分类）、date（日期）。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    sample = non_null.astype(str).head(200)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= _NUMERIC_RATIO_THRESHOLD:
        return NUMERICAL
    parsed = _safe_to_datetime(sample)
    if parsed.notna().mean() >= _DATE_RATIO_THRESHOLD:
        return DATE
    return CATEGORICAL


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean、median、std、range、quartiles（含 "25%"、"75%"）。
    分类字段返回：counts、frequencies（频率为 0~1 小数）、mode、unique_count。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    field_type = detect_field_type(series)

    if field_type == NUMERICAL:
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            raise ValueError("该字段没有可用的数值数据。")
        quartiles = values.quantile([0.25, 0.75])
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        if pd.isna(std):
            std = 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.loc[0.25]),
                "75%": float(quartiles.loc[0.75]),
            },
        }

    non_null = series.dropna()
    total = len(non_null)
    labels = non_null.astype(str)
    value_counts = labels.value_counts()
    counts = {str(k): int(v) for k, v in value_counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。

    method: "width" 等宽分箱（pd.cut），"frequency" 等频分箱（pd.qcut）。
    返回列：区间、频数、频率、累计频数。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    numeric = pd.to_numeric(df[column], errors="coerce").dropna()
    if numeric.empty:
        raise ValueError("该字段没有可用的数值数据。")
    if bins < 1:
        raise ValueError("箱数必须为正整数。")
    if method == "width":
        categories = pd.cut(numeric, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(numeric, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width 或 frequency。")
    counts = categories.value_counts(sort=False)
    total = len(numeric)
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(v) for v in counts.values],
    })
    result["频率"] = result["频数"] / total
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    numeric_columns = [c for c in df.columns if detect_field_type(df[c]) == NUMERICAL]
    if len(numeric_columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    frame = pd.DataFrame({
        str(c): pd.to_numeric(df[c], errors="coerce") for c in numeric_columns
    })
    return frame.corr(method=method)
