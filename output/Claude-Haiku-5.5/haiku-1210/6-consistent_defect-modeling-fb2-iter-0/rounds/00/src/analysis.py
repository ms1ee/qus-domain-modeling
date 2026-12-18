"""统计分析模块：字段分类、描述统计、异常检测、频数分布与相关性分析。"""
import warnings

import numpy as np
import pandas as pd

CATEGORICAL_MAX_DISTINCT = 10
DATE_PARSE_THRESHOLD = 0.9

NUMERICAL = "numerical"
TEXT = "text"
DATE = "date"


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def is_numeric_field(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def is_date_field(series):
    """判断字段是否为日期型：datetime 类型，或绝大多数非空值可被解析为日期的文本。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if is_numeric_field(series) or pd.api.types.is_bool_dtype(series):
        return False
    non_null = series.dropna()
    if non_null.empty:
        return False
    sample = non_null.head(200).astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    return bool(parsed.notna().mean() >= DATE_PARSE_THRESHOLD)


def classify_field(series):
    """字段数据类型：numerical（数值型）、date（日期型）、text（文本型）。"""
    if is_numeric_field(series):
        return NUMERICAL
    if is_date_field(series):
        return DATE
    return TEXT


def is_numerical_stat_field(series):
    """唯一值数量超过 10 的数值字段按数值字段统计，否则按分类字段统计。"""
    return (
        classify_field(series) == NUMERICAL
        and series.nunique(dropna=True) > CATEGORICAL_MAX_DISTINCT
    )


def field_metadata(df):
    """返回每个字段的元数据列表：name、dataType、distinctCount、missingRate（0~1 小数）。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        rows.append({
            "name": str(column),
            "dataType": classify_field(series),
            "distinctCount": int(series.nunique(dropna=True)),
            "missingRate": float(series.isna().sum() / total) if total else 0.0,
        })
    return rows


def record_missing_summary(df):
    """记录维度的缺失统计：完整记录数、含缺失记录数及占比（不提供字段级统计）。"""
    total = len(df)
    incomplete = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total": total,
        "complete": total - incomplete,
        "incomplete": incomplete,
        "incomplete_rate": (incomplete / total) if total else 0.0,
    }


def iqr_bounds(values):
    """计算 IQR 异常值边界，返回 (下界, 上界)。"""
    numeric = pd.to_numeric(values, errors="coerce").dropna()
    if numeric.empty:
        raise ValueError("该字段没有有效的数值数据。")
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def zscore_params(values):
    """返回均值与样本标准差 (mean, std)。标准差为 0 时抛出异常。"""
    numeric = pd.to_numeric(values, errors="coerce").dropna()
    if numeric.empty:
        raise ValueError("该字段没有有效的数值数据。")
    mean = float(numeric.mean())
    std = float(numeric.std(ddof=1)) if len(numeric) > 1 else 0.0
    if std == 0 or np.isnan(std):
        raise ValueError("标准差为 0，无法进行 Z-score 计算。")
    return mean, std


def zscore_normalize(df, column):
    """Z-score 标准化：返回 (x - mean) / std 的 Series。"""
    _require_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    mean, std = zscore_params(values)
    return (values - mean) / std


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段的异常记录，返回异常行组成的 DataFrame。"""
    _require_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    lower, upper = iqr_bounds(values)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def detect_outliers_zscore(df, column, threshold):
    """使用 Z-score 阈值识别异常记录（|z| > threshold），返回异常行 DataFrame。"""
    _require_column(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    z_values = zscore_normalize(df, column)
    mask = (z_values.abs() > threshold).fillna(False).astype(bool)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段（唯一值数 > 10）返回：
        mean, median, std, range, quartiles {"25%", "75%"}
    其余字段（分类统计）返回：
        counts {取值: 频数}, frequencies {取值: 频率(0~1)}, mode, unique_count
    """
    _require_column(df, column)
    series = df[column]
    if is_numerical_stat_field(series):
        values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段“{column}”没有有效的数值数据。")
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

    non_null = series.dropna()
    total = len(non_null)
    value_counts = non_null.astype(str).value_counts()
    counts = {str(key): int(val) for key, val in value_counts.items()}
    frequencies = {key: (val / total if total else 0.0) for key, val in counts.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(df, column, bins=10, method="equal_width"):
    """数值字段频数分布。method: equal_width（等宽）或 equal_frequency（等频）。

    返回 DataFrame，列为 lower_bound、upper_bound、count。
    """
    _require_column(df, column)
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = pd.to_numeric(df[column], errors="coerce").dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效的数值数据。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins)
    elif method == "equal_frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式无效，应为 equal_width 或 equal_frequency。")
    counts = categories.value_counts().sort_index()
    rows = [
        {
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "count": int(count),
        }
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "count"])


def correlation_analysis(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵，method 为 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，应为 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要选择两个数值字段。")
    data = {}
    for column in columns:
        _require_column(df, column)
        if not is_numeric_field(df[column]):
            raise ValueError(f"字段“{column}”不是数值字段。")
        data[column] = pd.to_numeric(df[column], errors="coerce")
    return pd.DataFrame(data).corr(method=method)
