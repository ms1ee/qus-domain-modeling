"""数据内容清洗模块：缺失值统计与处理、Z-score 标准化、异常值处理。"""

import pandas as pd

import analysis
from utils import require_column, is_numeric_column

FILL_METHODS = ("mean", "median", "mode")
CUSTOM_PREFIX = "custom:"
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_HANDLING = ("mark", "cap", "delete")


def missing_by_field(df: pd.DataFrame) -> pd.DataFrame:
    """按字段统计缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": col,
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "缺失数量", "缺失比例"])


def missing_by_record(df: pd.DataFrame) -> dict:
    """按记录统计含缺失值的记录情况。"""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum())
    return {
        "总记录数": total,
        "含缺失值记录数": with_missing,
        "完整记录数": total - with_missing,
        "含缺失值记录比例": round(with_missing / total, 4) if total else 0.0,
    }


def delete_missing_rows(df: pd.DataFrame, columns: list[str] | None = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为空时针对全部字段。"""
    if columns:
        for col in columns:
            require_column(df, col)
    return df.dropna(subset=columns or None).reset_index(drop=True)


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """对指定字段的缺失值进行填充。

    method 取值：
      - "mean"：均值（仅数值型）
      - "median"：中位数（仅数值型）
      - "mode"：众数
      - "custom:<值>"：自定义值（数值型字段需为数字）
    返回填充后的 DataFrame 副本。
    """
    require_column(df, column)
    if not isinstance(method, str):
        raise ValueError("填充方法必须为字符串。")
    method = method.strip()
    result = df.copy()
    series = result[column]
    numeric = is_numeric_column(series)

    if method in ("mean", "median"):
        if not numeric:
            raise ValueError("均值与中位数填充仅适用于数值型字段。")
        value = series.mean() if method == "mean" else series.median()
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 {column} 没有可用的众数。")
        value = modes.iloc[0]
    elif method.startswith(CUSTOM_PREFIX):
        raw = method[len(CUSTOM_PREFIX):]
        if numeric:
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError("数值型字段的自定义填充值必须为数字。") from exc
        else:
            value = raw
    else:
        raise ValueError(f"不支持的填充方法：{method}")

    result[column] = series.fillna(value)
    return result


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """计算 Z-score 标准化值，并依据阈值标记异常记录。

    新增列：
      - "<字段>_zscore"：标准化值
      - "<字段>_z异常"：|z| 超过阈值时为 True
    """
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    series = analysis._numeric_series(df, column)
    z_values = analysis.zscore_series(series)
    result = df.copy()
    result[f"{column}_zscore"] = z_values.round(4)
    result[f"{column}_z异常"] = z_values.abs() > threshold
    return result


def handle_outliers(df: pd.DataFrame, column: str, method: str, handling: str,
                    threshold: float | None = None) -> pd.DataFrame:
    """异常值处理。

    method: "iqr" 或 "zscore"（zscore 需提供阈值）
    handling:
      - "mark"：新增 "<字段>_异常标记" 列
      - "cap"：将异常值替换为边界值（IQR 边界或均值 ± 阈值·标准差）
      - "delete"：删除异常记录
    """
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法无效。")
    if handling not in OUTLIER_HANDLING:
        raise ValueError("异常值处理方式无效。")
    series = analysis._numeric_series(df, column)

    if method == "iqr":
        mask = analysis.iqr_outlier_mask(series)
        lower, upper = analysis.iqr_bounds(series)
    else:
        if threshold is None or threshold <= 0:
            raise ValueError("Z-score 方法需要提供大于 0 的阈值。")
        clean = series.dropna()
        mean, std = clean.mean(), clean.std()
        z_values = analysis.zscore_series(series)
        mask = z_values.abs() > threshold
        lower, upper = mean - threshold * std, mean + threshold * std

    result = df.copy()
    if handling == "mark":
        result[f"{column}_异常标记"] = mask
    elif handling == "cap":
        result[column] = series.clip(lower=lower, upper=upper)
    else:
        result = result[~mask].reset_index(drop=True)
    return result
