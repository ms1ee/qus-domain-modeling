"""统计分析模块：字段类型识别、描述性统计、IQR异常值检测、频数分布与相关系数计算。"""

import re

import numpy as np
import pandas as pd

CATEGORY_THRESHOLD = 10
_DATE_PATTERN = re.compile(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}([ T]\d{1,2}:\d{2}(:\d{2})?)?$")


def ensure_column(df, column):
    """校验字段存在。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _is_numeric_like(series) -> bool:
    """判断字段是否为数值型，或所有非空值均可解析为数字（如数字字符串）。"""
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    values = series.dropna()
    if values.empty:
        return False
    converted = pd.to_numeric(values, errors="coerce")
    return bool(converted.notna().all())


def infer_field_type(series) -> str:
    """识别字段类型：numerical（数值型）、date（日期型）、text（文本型）。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_bool_dtype(series):
        return "text"
    if _is_numeric_like(series):
        return "numerical"
    values = series.dropna()
    if values.empty:
        return "text"
    sample = [str(v).strip() for v in values.head(50)]
    if all(_DATE_PATTERN.match(s) for s in sample):
        return "date"
    return "text"


def is_categorical_field(series) -> bool:
    """数值字段且唯一值数量不超过阈值时视为分类字段。"""
    return (infer_field_type(series) == "numerical"
            and numeric_values(series).nunique() <= CATEGORY_THRESHOLD)


def ensure_numeric(df, column):
    """校验字段为数值字段。"""
    ensure_column(df, column)
    if infer_field_type(df[column]) != "numerical":
        raise ValueError(f"字段“{column}”不是数值字段，无法执行该操作。")


def numeric_values(series) -> pd.Series:
    """转换为有效浮点数值序列（去除缺失与无法转换的值）。"""
    return pd.to_numeric(series, errors="coerce").astype(float).dropna()


def iqr_bounds(series):
    """计算 IQR 异常值边界 (下界, 上界)。"""
    values = numeric_values(series)
    if values.empty:
        raise ValueError("该字段没有有效数值，无法计算四分位距。")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def iqr_outlier_mask(df, column) -> pd.Series:
    """返回 IQR 方法识别的异常值布尔掩码。"""
    ensure_numeric(df, column)
    values = pd.to_numeric(df[column], errors="coerce").astype(float)
    if numeric_values(df[column]).empty:
        return pd.Series(False, index=df.index)
    lower, upper = iqr_bounds(df[column])
    return ((values < lower) | (values > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。无有效数值时返回空表。"""
    mask = iqr_outlier_mask(df, column)
    return df.loc[mask].copy()


def _plain(value):
    """将 numpy 标量与特殊对象转换为普通 Python 对象。"""
    if isinstance(value, np.generic):
        value = value.item()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _smallest_mode(counts: pd.Series):
    """从频数序列中取频数最大的取值；并列时取最小的取值（与 Series.mode() 一致）。"""
    if counts.empty:
        return None
    max_count = counts.max()
    candidates = [k for k, v in counts.items() if v == max_count]
    try:
        return min(candidates)
    except TypeError:
        return candidates[0]


def get_descriptive_stats(df, column) -> dict:
    """计算描述性统计。

    数值字段（唯一值数量超过10）返回 mean/median/std/range/quartiles；
    其他字段（分类数值字段、文本字段、日期字段）返回 counts/frequencies/mode/unique_count。
    """
    ensure_column(df, column)
    series = df[column]
    if infer_field_type(series) == "numerical" and numeric_values(series).nunique() > CATEGORY_THRESHOLD:
        values = numeric_values(series)
        if values.empty:
            return {"mean": None, "median": None, "std": None, "range": None,
                    "quartiles": {"25%": None, "75%": None}}
        q1, q3 = values.quantile([0.25, 0.75])
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": float(q1), "75%": float(q3)},
        }

    non_null = series.dropna()
    if infer_field_type(series) == "numerical":
        non_null = numeric_values(series)
    counts = non_null.value_counts()
    total = int(counts.sum())
    counts_dict = {_plain(k): int(v) for k, v in counts.items()}
    freq_dict = {_plain(k): (int(v) / total if total else 0.0) for k, v in counts.items()}
    mode = _plain(_smallest_mode(counts))
    return {
        "counts": counts_dict,
        "frequencies": freq_dict,
        "mode": mode,
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df, column, bins=10, method="width") -> pd.DataFrame:
    """数值字段频数分布表。method: width（等宽分箱）或 frequency（等频分箱）。"""
    ensure_numeric(df, column)
    values = numeric_values(df[column])
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "width":
        cut = pd.cut(values, bins=bins)
    elif method == "frequency":
        cut = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    counts = cut.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率"] = result["频数"] / total if total else 0.0
    result["累计频率"] = result["频率"].cumsum()
    return result


def correlation_matrix(df, columns, method="pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵。method: pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("相关分析至少需要两个数值字段。")
    for col in columns:
        ensure_numeric(df, col)
    numeric = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce").astype(float)
                            for c in columns})
    return numeric.corr(method=method)
