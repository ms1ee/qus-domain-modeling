"""数据内容清洗（异常值）与统计分析模块。"""
import numpy as np
import pandas as pd

IQR_MULTIPLIER = 1.5
OUTLIER_ACTIONS = {
    "mark": "标记异常值（新增标记列）",
    "remove": "删除异常值所在记录",
    "clip": "截断到 IQR 边界值",
    "nan": "替换为缺失值",
    "median": "替换为非异常值中位数",
}


def _numeric_series(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段 {column} 不是数值型字段，无法进行该分析。")
    return series


def iqr_bounds(df, column, multiplier=IQR_MULTIPLIER):
    """计算 IQR 异常值判定边界，返回 (下界, 上界)。"""
    s = _numeric_series(df, column).dropna()
    if s.empty:
        raise ValueError(f"字段 {column} 没有有效数值，无法计算边界。")
    q1 = s.quantile(0.25)
    q3 = s.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - multiplier * iqr), float(q3 + multiplier * iqr)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别异常值，返回异常值所在的行（DataFrame）。"""
    series = _numeric_series(df, column)
    lower, upper = iqr_bounds(df, column)
    mask = ((series < lower) | (series > upper)).fillna(False).values
    return df[mask].copy()


def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化，结果写入新列（默认 字段名_zscore），返回新 DataFrame。"""
    series = _numeric_series(df, column).astype(float)
    mean = series.mean()
    std = series.std()
    out = df.copy()
    name = new_column or f"{column}_zscore"
    if pd.isna(std) or std == 0:
        out[name] = np.where(series.isna(), np.nan, 0.0)
    else:
        out[name] = (series - mean) / std
    return out


def handle_outliers(df, column, action):
    """按 IQR 规则处理异常值，action 取值见 OUTLIER_ACTIONS。"""
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    series = _numeric_series(df, column)
    lower, upper = iqr_bounds(df, column)
    mask = ((series < lower) | (series > upper)).fillna(False).values
    out = df.copy()
    if action == "mark":
        out[f"{column}_是否异常"] = mask
    elif action == "remove":
        out = out[~mask].reset_index(drop=True)
    elif action == "clip":
        out[column] = series.clip(lower, upper)
    elif action == "nan":
        out.loc[mask, column] = np.nan
    else:
        median = series[~mask].median()
        out.loc[mask, column] = median
    return out


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean、median、std、range（最大值-最小值）、quartiles（{"25%": ..., "75%": ...}）。
    分类字段返回：counts（取值->频数）、frequencies（取值->频率）、mode（众数）、unique_count（唯一值数量）。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        s = series.dropna().astype(float)
        if s.empty:
            nan = float("nan")
            return {"mean": nan, "median": nan, "std": nan, "range": nan,
                    "quartiles": {"25%": nan, "75%": nan}}
        q = s.quantile([0.25, 0.75])
        return {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": float(s.std()),
            "range": float(s.max() - s.min()),
            "quartiles": {"25%": float(q.loc[0.25]), "75%": float(q.loc[0.75])},
        }
    s = series.dropna()
    counts = s.value_counts(sort=True)
    total = int(counts.sum())
    counts_dict = {k: int(v) for k, v in counts.items()}
    freq_dict = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    mode = counts.index[0] if not counts.empty else None
    return {
        "counts": counts_dict,
        "frequencies": freq_dict,
        "mode": mode,
        "unique_count": int(s.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。method: width（等宽分箱）或 frequency（等频分箱）。"""
    s = _numeric_series(df, column).dropna().astype(float)
    if s.empty:
        raise ValueError("该字段没有有效数据。")
    if bins < 1:
        raise ValueError("分箱数必须大于等于 1。")
    if method == "width":
        cats = pd.cut(s, bins=bins, include_lowest=True)
    elif method == "frequency":
        cats = pd.qcut(s, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width 或 frequency。")
    counts = cats.value_counts(sort=False)
    total = len(s)
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "下限": float(interval.left),
            "上限": float(interval.right),
            "频数": int(count),
            "频率": count / total,
            "累计频数": cumulative,
            "累计频率": cumulative / total,
        })
    return pd.DataFrame(rows)


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵，method: pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    for col in columns:
        _numeric_series(df, col)
    return df[list(columns)].corr(method=method)
