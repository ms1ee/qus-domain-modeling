"""统计分析：描述性统计、异常值检测与处理、频率分布、相关系数。"""
from typing import Sequence

import pandas as pd

from data_io import is_numeric_series
from utils import OperationError


def numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """将字段转换为数值序列（无法转换的值为 NaN）。"""
    if column not in df.columns:
        raise OperationError(f"字段“{column}”不存在。")
    series = pd.to_numeric(df[column], errors="coerce").astype(float)
    if series.dropna().empty:
        raise OperationError(f"字段“{column}”不包含可用于计算的数值。")
    return series


def outlier_bounds(df: pd.DataFrame, column: str, method: str = "iqr", threshold: float = 3.0):
    """返回异常值判定的下界与上界。method: 'iqr' 或 'zscore'。"""
    s = numeric_series(df, column).dropna()
    if method == "iqr":
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)
    if method == "zscore":
        if threshold <= 0:
            raise OperationError("Z-score 阈值必须大于 0。")
        mean = s.mean()
        std = s.std(ddof=1)
        if pd.isna(std):
            std = 0.0
        return float(mean - threshold * std), float(mean + threshold * std)
    raise OperationError("不支持的异常检测方法。")


def outlier_mask(df: pd.DataFrame, column: str, method: str = "iqr", threshold: float = 3.0) -> pd.Series:
    """返回异常值布尔掩码。"""
    s = numeric_series(df, column)
    lower, upper = outlier_bounds(df, column, method, threshold)
    return ((s < lower) | (s > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR（四分位距）算法识别数值字段异常值，返回异常记录行。"""
    mask = outlier_mask(df, column, "iqr")
    return df.loc[mask].copy()


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """使用 Z-score 阈值识别异常值，返回异常记录行。"""
    mask = outlier_mask(df, column, "zscore", threshold)
    return df.loc[mask].copy()


def add_zscore_column(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z-score 标准化：新增 '<字段>_Z分数' 列。"""
    s = numeric_series(df, column)
    mean = s.mean()
    std = s.std(ddof=1)
    if pd.notna(std) and std != 0:
        z = (s - mean) / std
    else:
        z = s * 0.0
    out = df.copy()
    out[f"{column}_Z分数"] = z
    return out


def handle_outliers(df: pd.DataFrame, column: str, method: str, handling: str, threshold: float = 3.0):
    """异常值处理。
    method: 'iqr' / 'zscore'；handling: 'mark'（标记）/ 'replace_bounds'（替换为边界值）/
    'replace_median'（替换为中位数）/ 'remove'（删除异常记录）。
    返回 (处理后的 DataFrame, 异常值数量)。"""
    s = numeric_series(df, column)
    mask = outlier_mask(df, column, method, threshold)
    count = int(mask.sum())
    out = df.copy()
    if handling == "mark":
        out[f"{column}_异常标记"] = mask.values
    elif handling == "replace_bounds":
        lower, upper = outlier_bounds(df, column, method, threshold)
        out[column] = s.clip(lower=lower, upper=upper)
    elif handling == "replace_median":
        out[column] = s.mask(mask, s.median())
    elif handling == "remove":
        out = out.loc[~mask].reset_index(drop=True)
    else:
        raise OperationError("不支持的异常值处理方式。")
    return out, count


def get_descriptive_stats(df, column):
    """描述性统计。
    数值字段返回 mean/median/std/range/quartiles({'25%','75%'})；
    分类字段返回 counts/frequencies（值→频数/频率）/mode/unique_count。"""
    if column not in df.columns:
        raise OperationError(f"字段“{column}”不存在。")
    series = df[column]
    if is_numeric_series(series):
        num = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if num.empty:
            raise OperationError(f"字段“{column}”没有有效数值。")
        std = float(num.std(ddof=1)) if len(num) > 1 else 0.0
        if pd.isna(std):
            std = 0.0
        return {
            "mean": float(num.mean()),
            "median": float(num.median()),
            "std": std,
            "range": float(num.max() - num.min()),
            "quartiles": {
                "25%": float(num.quantile(0.25)),
                "75%": float(num.quantile(0.75)),
            },
        }
    non_null = series.dropna()
    if non_null.empty:
        raise OperationError(f"字段“{column}”没有有效取值。")
    value_counts = non_null.astype(str).value_counts()
    total = int(value_counts.sum())
    counts = {str(k): int(v) for k, v in value_counts.items()}
    frequencies = {str(k): (int(v) / total) for k, v in value_counts.items()}
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": str(value_counts.index[0]),
        "unique_count": int(value_counts.size),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width", bins: int = 10) -> pd.DataFrame:
    """数值字段频率分布表（等宽或等频分箱）。返回列：区间下限、区间上限、频数、频率。"""
    s = numeric_series(df, column).dropna()
    if bins < 1:
        raise OperationError("分箱数量必须为正整数。")
    try:
        if method == "equal_width":
            cats = pd.cut(s, bins=bins, include_lowest=True)
        elif method == "equal_frequency":
            cats = pd.qcut(s, q=bins, duplicates="drop")
        else:
            raise OperationError("不支持的分箱方式。")
    except ValueError as exc:
        raise OperationError(f"分箱失败：{exc}")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率"])


def correlation(df: pd.DataFrame, col1: str, col2: str, method: str = "pearson") -> float:
    """两个数值字段的相关系数（pearson / spearman）。"""
    if method not in ("pearson", "spearman"):
        raise OperationError("相关系数方法仅支持 pearson 或 spearman。")
    a = numeric_series(df, col1).rename("x")
    b = numeric_series(df, col2).rename("y")
    pair = pd.concat([a, b], axis=1).dropna()
    if len(pair) < 3:
        raise OperationError("有效样本不足（至少需要 3 组成对数据）。")
    coef = pair["x"].corr(pair["y"], method=method)
    if pd.isna(coef):
        raise OperationError("无法计算相关系数（可能某字段为常数）。")
    return float(coef)


def correlation_matrix(df: pd.DataFrame, columns: Sequence[str], method: str = "pearson") -> pd.DataFrame:
    """多个数值字段的相关矩阵。"""
    if method not in ("pearson", "spearman"):
        raise OperationError("相关系数方法仅支持 pearson 或 spearman。")
    numeric_df = pd.DataFrame({c: numeric_series(df, c) for c in columns})
    return numeric_df.corr(method=method)
