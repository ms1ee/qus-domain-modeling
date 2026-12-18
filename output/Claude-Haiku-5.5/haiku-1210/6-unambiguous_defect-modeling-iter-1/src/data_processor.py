"""数据内容清洗模块：缺失值统计、删除与填充，异常值处理。"""

import pandas as pd

from analysis import outlier_bounds, outlier_mask, to_numeric_series

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill", "constant")
OUTLIER_MODES = ("mark", "clip", "nan", "median", "delete")


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """按指定方法填充字段缺失值，返回填充后的 DataFrame（不修改原对象）。

    method 取值：mean、median、mode、zero、ffill、bfill，或 "constant:<值>"。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    out = df.copy()
    series = out[column]
    if method in ("mean", "median"):
        num = to_numeric_series(series)
        if num is None:
            raise ValueError("均值/中位数填充仅适用于数值型字段。")
        fill_value = num.mean() if method == "mean" else num.median()
        if pd.isna(fill_value):
            raise ValueError("字段没有有效数值，无法计算填充值。")
        out[column] = num.fillna(float(fill_value))
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            return out
        out[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        num = to_numeric_series(series)
        if num is None:
            raise ValueError("填充 0 仅适用于数值型字段。")
        out[column] = num.fillna(0.0)
    elif method == "ffill":
        out[column] = series.ffill()
    elif method == "bfill":
        out[column] = series.bfill()
    elif method.startswith("constant:"):
        value = method[len("constant:"):]
        if value == "":
            raise ValueError("常量填充值不能为空。")
        if to_numeric_series(series) is not None:
            try:
                value = float(value)
            except ValueError:
                raise ValueError("数值字段的常量填充值必须为数字。")
        out[column] = series.fillna(value)
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    return out


def delete_missing_rows(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    """删除在指定字段（默认全部字段）中存在缺失值的记录。"""
    subset = list(columns) if columns else None
    return df.dropna(subset=subset).reset_index(drop=True)


def missing_statistics(df: pd.DataFrame) -> pd.DataFrame:
    """按字段与记录两个维度统计缺失情况。

    返回列：维度、名称、数量、比例。
    """
    total = len(df)
    rows = []
    for col in df.columns:
        cnt = int(df[col].isna().sum())
        rows.append({
            "维度": "字段",
            "名称": str(col),
            "数量": cnt,
            "比例": (cnt / total) if total else 0.0,
        })
    per_row = df.isna().sum(axis=1)
    with_missing = int((per_row > 0).sum())
    complete = total - with_missing
    rows.append({
        "维度": "记录",
        "名称": "含缺失值的记录",
        "数量": with_missing,
        "比例": (with_missing / total) if total else 0.0,
    })
    rows.append({
        "维度": "记录",
        "名称": "完整记录",
        "数量": complete,
        "比例": (complete / total) if total else 0.0,
    })
    return pd.DataFrame(rows, columns=["维度", "名称", "数量", "比例"])


def handle_outliers(df: pd.DataFrame, column: str, mode: str, method: str = "iqr",
                    z_threshold: float = 3.0) -> pd.DataFrame:
    """处理数值字段中的异常值。

    mode: mark（新增标记列）、clip（截断至边界）、nan（替换为空值）、
          median（替换为中位数）、delete（删除异常记录）。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if mode not in OUTLIER_MODES:
        raise ValueError(f"不支持的异常值处理方式：{mode}")
    num = to_numeric_series(df[column])
    if num is None:
        raise ValueError("异常值处理仅适用于数值型字段。")
    mask = outlier_mask(num, method, z_threshold)
    out = df.copy()
    if mode == "mark":
        out[f"{column}_是否异常"] = mask.values
    elif mode == "clip":
        lower, upper = outlier_bounds(num, method, z_threshold)
        out[column] = num.clip(lower=lower, upper=upper)
    elif mode == "nan":
        out[column] = num.mask(mask)
    elif mode == "median":
        out[column] = num.mask(mask, num.median())
    elif mode == "delete":
        out = out.loc[~mask.values].reset_index(drop=True)
    return out
