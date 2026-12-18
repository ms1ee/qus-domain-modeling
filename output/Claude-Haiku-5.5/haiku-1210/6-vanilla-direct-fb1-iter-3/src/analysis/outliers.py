"""异常值检测（IQR / Z-score）、Z-score 标准化与异常值处理。"""
import pandas as pd


def _numeric_series(df: pd.DataFrame, column) -> pd.Series:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = pd.to_numeric(df[column], errors="coerce")
    if series.dropna().empty:
        raise ValueError(f"字段 {column} 不包含可用的数值数据")
    return series


def iqr_bounds(series: pd.Series):
    """返回 IQR 方法的下界与上界（1.5 倍四分位距）。"""
    values = series.dropna()
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def zscore_values(series: pd.Series) -> pd.Series:
    """计算 Z-score（总体标准差）。标准差为 0 时返回 0。"""
    values = series.dropna()
    mean = float(values.mean())
    std = float(values.std(ddof=0))
    if not std or pd.isna(std):
        zeros = pd.Series(0.0, index=series.index)
        return zeros.where(series.notna())
    return (series - mean) / std


def _zscore_bounds(series: pd.Series, threshold: float):
    values = series.dropna()
    mean = float(values.mean())
    std = float(values.std(ddof=0))
    return mean - threshold * std, mean + threshold * std


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    series = _numeric_series(df, column)
    lower, upper = iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def detect_outliers_zscore(df: pd.DataFrame, column, threshold: float = 3.0) -> pd.DataFrame:
    """使用 Z-score 阈值识别异常值（|Z| > threshold），返回异常值所在的行。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0")
    series = _numeric_series(df, column)
    z = zscore_values(series)
    mask = (z.abs() > threshold).fillna(False).astype(bool)
    return df.loc[mask].copy()


def zscore_normalize(df: pd.DataFrame, column, new_column=None) -> pd.DataFrame:
    """Z-score 标准化，新增标准化字段（默认名为 <字段>_zscore）。"""
    series = _numeric_series(df, column)
    result = df.copy()
    name = new_column if new_column else f"{column}_zscore"
    result[name] = zscore_values(series)
    return result


def handle_outliers(df: pd.DataFrame, column, detect: str = "iqr",
                    action: str = "mark", threshold: float = 3.0) -> pd.DataFrame:
    """异常值处理。

    detect: "iqr" 或 "zscore"（zscore 需要 threshold）。
    action: "mark" 新增标记列；"remove" 删除异常记录；
            "median" 替换为中位数；"clip" 截断到边界值。
    """
    series = _numeric_series(df, column)
    if detect == "iqr":
        lower, upper = iqr_bounds(series)
    elif detect == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0")
        lower, upper = _zscore_bounds(series, threshold)
    else:
        raise ValueError("检测方法无效")

    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    result = df.copy()

    if action == "mark":
        result[f"{column}_异常标记"] = mask.values
        return result
    if action == "remove":
        return result.loc[~mask].reset_index(drop=True)
    if action == "median":
        median = float(series[~mask].median())
        result[column] = series.where(~mask, median)
        return result
    if action == "clip":
        result[column] = series.clip(lower, upper)
        return result
    raise ValueError("异常值处理方式无效")
