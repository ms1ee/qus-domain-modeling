"""统计分析与异常值检测模块：描述性统计、IQR/Z-score 异常值检测、频数分布与相关系数。"""
import pandas as pd

IQR_FACTOR = 1.5
OUTLIER_METHODS = {"iqr": "IQR 四分位距法（1.5 倍 IQR）", "zscore": "Z-score 标准差法"}
OUTLIER_HANDLING = {
    "mark": "仅标记（新增异常标记列）",
    "clip": "截断至边界值",
    "median": "替换为中位数",
    "nan": "替换为空值",
    "delete": "删除异常记录",
}
DISTRIBUTION_METHODS = {"equal_width": "等宽分箱", "equal_frequency": "等频分箱"}
CORRELATION_METHODS = {"pearson": "Pearson 相关系数", "spearman": "Spearman 秩相关系数"}


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _to_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def is_numeric_column(series):
    """判断字段是否为数值型（允许少量非数值文本，占比低于 5%）。"""
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    non_null = series.dropna()
    if non_null.empty:
        return False
    return float(pd.to_numeric(non_null, errors="coerce").notna().mean()) >= 0.95


def to_numeric_series(df, column):
    _check_column(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    if numeric.notna().sum() == 0:
        raise ValueError(f"字段 '{column}' 中没有有效的数值。")
    return numeric


def iqr_bounds(numeric, factor=IQR_FACTOR):
    """返回 (Q1, Q3, 下界, 上界)。"""
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - factor * iqr, q3 + factor * iqr


def zscore_values(numeric):
    """Z-score 标准化：(x - 均值) / 样本标准差；标准差为 0 时返回全 0。"""
    mean = numeric.mean()
    std = numeric.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=numeric.index)
    return (numeric - mean) / std


def add_zscore_column(df, column, new_name=None):
    """新增 Z-score 标准化列，返回新 DataFrame。"""
    numeric = to_numeric_series(df, column)
    result = df.copy()
    name = new_name or f"{column}_zscore"
    result[name] = zscore_values(numeric)
    return result


def detect_outliers_iqr(df, column):
    """IQR 算法识别异常值，返回异常值所在的行（DataFrame）。"""
    numeric = to_numeric_series(df, column)
    _, _, lower, upper = iqr_bounds(numeric)
    mask = (numeric < lower) | (numeric > upper)
    return df[mask].copy()


def detect_outliers_zscore(df, column, threshold=3.0):
    """Z-score 方法识别异常值（|z| > threshold），返回异常值所在的行。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    numeric = to_numeric_series(df, column)
    mask = zscore_values(numeric).abs() > threshold
    return df[mask].copy()


def handle_outliers(df, column, method="iqr", handling="mark", threshold=3.0):
    """异常值处理。返回 (新DataFrame, 异常值数量)。
    handling: mark（标记）/ clip（截断）/ median（中位数替换）/ nan（空值替换）/ delete（删除）。
    """
    if method not in OUTLIER_METHODS:
        raise ValueError("不支持的异常值检测方法。")
    if handling not in OUTLIER_HANDLING:
        raise ValueError("不支持的异常值处理方式。")
    numeric = to_numeric_series(df, column)
    if method == "iqr":
        _, _, lower, upper = iqr_bounds(numeric)
        mask = (numeric < lower) | (numeric > upper)
    else:
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        mean = numeric.mean()
        std = numeric.std(ddof=1)
        std = 0.0 if pd.isna(std) else float(std)
        lower = mean - threshold * std
        upper = mean + threshold * std
        mask = zscore_values(numeric).abs() > threshold
    count = int(mask.sum())
    result = df.copy()
    if handling == "mark":
        result[f"{column}_异常标记"] = mask
    elif handling == "delete":
        result = result[~mask].reset_index(drop=True)
    elif handling == "nan":
        result[column] = numeric.mask(mask)
    elif handling == "median":
        result[column] = numeric.mask(mask, numeric.median())
    elif handling == "clip":
        result[column] = numeric.clip(lower=lower, upper=upper)
    return result, count


def get_descriptive_stats(df, column):
    """描述性统计。
    数值字段返回: mean, median, std（样本标准差）, range, quartiles({"25%", "75%"})。
    分类字段返回: counts, frequencies（频率 0~1）, mode（众数，多个用逗号分隔）, unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        numeric = pd.to_numeric(series, errors="coerce").dropna()
        if numeric.empty:
            raise ValueError("该字段没有有效数值，无法计算描述性统计。")
        std = float(numeric.std(ddof=1)) if len(numeric) > 1 else 0.0
        return {
            "mean": float(numeric.mean()),
            "median": float(numeric.median()),
            "std": std,
            "range": float(numeric.max() - numeric.min()),
            "quartiles": {
                "25%": float(numeric.quantile(0.25)),
                "75%": float(numeric.quantile(0.75)),
            },
        }
    texts = series.dropna().map(_to_text)
    total = len(texts)
    counts = texts.value_counts()
    counts_dict = {str(k): int(v) for k, v in counts.items()}
    frequencies = {str(k): (float(v) / total if total else 0.0) for k, v in counts.items()}
    if total:
        modes = counts[counts == counts.max()].index.tolist()
        mode_text = ", ".join(str(m) for m in modes)
    else:
        mode_text = ""
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode_text,
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """数值字段频数分布表（等宽或等频分箱）。"""
    if method not in DISTRIBUTION_METHODS:
        raise ValueError("不支持的分箱方式。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    numeric = to_numeric_series(df, column).dropna()
    if method == "equal_width":
        if numeric.min() == numeric.max():
            raise ValueError("字段取值完全相同，无法进行等宽分箱。")
        categories = pd.cut(numeric, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(numeric, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = table["频数"] / total
    table["累计频数"] = table["频数"].cumsum()
    table["累计频率"] = table["累计频数"] / total
    return table


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("不支持的相关系数方法。")
    if len(columns) < 2:
        raise ValueError("相关系数计算至少需要两个字段。")
    frame = pd.DataFrame({c: to_numeric_series(df, c) for c in columns})
    return frame.corr(method=method)


def correlation_pair(df, column_a, column_b, method="pearson"):
    """两个字段之间的相关系数，返回 {"method": ..., "coefficient": ...}。"""
    matrix = correlation_matrix(df, [column_a, column_b], method)
    coefficient = matrix.iloc[0, 1]
    if pd.isna(coefficient):
        raise ValueError("字段取值恒定或有效样本不足，无法计算相关系数。")
    return {"method": method, "coefficient": float(coefficient)}
