"""统计分析：IQR 异常值检测与处理、描述性统计、频数分布与相关系数。"""

import pandas as pd

try:
    from .utils import InputError, coerce_numeric, is_numerical_field, require_numeric
except ImportError:  # 作为顶层模块（src 目录在 sys.path 中）直接导入时
    from utils import InputError, coerce_numeric, is_numerical_field, require_numeric

CORRELATION_METHODS = [("pearson", "Pearson 相关系数"), ("spearman", "Spearman 秩相关系数")]
BIN_METHODS = [("equal_width", "等宽分箱"), ("equal_frequency", "等频分箱")]
OUTLIER_MODES = [("mark", "仅标记（新增异常标记列）"), ("clip", "替换为边界值"), ("missing", "替换为缺失值")]


def iqr_bounds(numeric):
    """返回 IQR 方法的下界与上界：[Q1 - 1.5*IQR, Q3 + 1.5*IQR]。"""
    q1 = numeric.quantile(0.25)
    q3 = numeric.quantile(0.75)
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的记录。"""
    numeric = require_numeric(df, column)
    lower, upper = iqr_bounds(numeric.dropna())
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def handle_outliers(df, column, mode="mark"):
    """异常值处理：mark 标记、clip 替换为边界值、missing 替换为缺失值。"""
    numeric = require_numeric(df, column)
    lower, upper = iqr_bounds(numeric.dropna())
    outlier_mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_异常标记"] = outlier_mask
    elif mode == "clip":
        result[column] = numeric.clip(lower, upper)
    elif mode == "missing":
        result[column] = numeric.mask(outlier_mask)
    else:
        raise InputError("不支持的异常值处理方式")
    return result


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回 mean/median/std/range/quartiles；
    分类字段返回 counts/frequencies/mode/unique_count。
    """
    if column not in df.columns:
        raise InputError(f"字段不存在：{column}")
    series = df[column]
    if is_numerical_field(series):
        numeric = coerce_numeric(series).dropna()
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
    values = series.dropna().astype(str)
    total = len(values)
    value_counts = values.value_counts()
    counts = {str(key): int(value) for key, value in value_counts.items()}
    frequencies = {key: (value / total if total else 0.0) for key, value in counts.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(df, column, method="equal_width", bin_count=10):
    """数值字段频数分布表，支持等宽/等频分箱。"""
    numeric = require_numeric(df, column).dropna()
    if numeric.empty:
        raise InputError("没有可用于分箱的数值")
    if bin_count < 2:
        raise InputError("分箱数量至少为 2")
    if method == "equal_width":
        binned = pd.cut(numeric, bins=bin_count, include_lowest=True)
    elif method == "equal_frequency":
        binned = pd.qcut(numeric, q=bin_count, duplicates="drop")
    else:
        raise InputError("不支持的分箱方式")
    counts = binned.value_counts(sort=False)
    rows = [{"下限": interval.left, "上限": interval.right, "频数": int(count)}
            for interval, count in counts.items()]
    return pd.DataFrame(rows, columns=["下限", "上限", "频数"])


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵。"""
    if method not in ("pearson", "spearman"):
        raise InputError("相关系数方法仅支持 pearson 或 spearman")
    if len(columns) < 2:
        raise InputError("至少选择两个数值字段")
    if len(set(columns)) != len(columns):
        raise InputError("相关系数字段不能重复")
    data = pd.DataFrame({column: require_numeric(df, column) for column in columns})
    return data.corr(method=method)


def correlation_pair(df, column1, column2, method="pearson"):
    matrix = correlation_matrix(df, [column1, column2], method)
    return {"method": method, "coefficient": float(matrix.iloc[0, 1])}
