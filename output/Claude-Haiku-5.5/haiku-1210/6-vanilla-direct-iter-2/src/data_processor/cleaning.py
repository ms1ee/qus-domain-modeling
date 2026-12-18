"""数据内容清洗模块：缺失值统计与处理、异常值处理与 Z-score 标准化。"""

import pandas as pd

from analysis.outliers import iqr_bounds, to_numeric_series
from analysis.statistics import detect_field_type, NUMERICAL

FILL_STATISTICS = ("mean", "median", "mode")


def field_missing_stats(df):
    """按字段统计缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "缺失数量": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
        })
    return pd.DataFrame(rows, columns=["字段名", "缺失数量", "缺失比例"])


def record_missing_stats(df):
    """按记录统计：每条记录的缺失字段数分布。"""
    total = len(df)
    per_record = df.isna().sum(axis=1)
    counts = per_record.value_counts().sort_index()
    result = pd.DataFrame({
        "缺失字段数": [int(i) for i in counts.index],
        "记录数": [int(v) for v in counts.values],
    })
    result["占比"] = result["记录数"].map(lambda v: f"{v / total:.2%}" if total else "0.00%")
    return result


def drop_missing_values(df, columns=None, how="any"):
    """删除含缺失值的记录。columns 为 None 时检查全部字段。"""
    if how not in ("any", "all"):
        raise ValueError("删除方式仅支持 any 或 all。")
    if columns is not None:
        for col in columns:
            if col not in df.columns:
                raise KeyError(f"字段不存在：{col}")
    return df.dropna(subset=columns, how=how).reset_index(drop=True)


def _parse_custom_value(text, series):
    if detect_field_type(series) == NUMERICAL:
        try:
            return float(text)
        except ValueError as exc:
            raise ValueError("数值字段的自定义填充值必须为数字。") from exc
    return text


def handle_missing_values_fill(df, column, method):
    """填充缺失值。

    method 为 "mean"（均值）、"median"（中位数）、"mode"（众数），
    其他任意字符串视为自定义填充值。返回填充后的 DataFrame 副本。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = df.copy()
    series = result[column]

    if method in ("mean", "median"):
        if detect_field_type(series) != NUMERICAL:
            raise ValueError("均值与中位数填充仅适用于数值字段。")
        numeric = pd.to_numeric(series, errors="coerce")
        value = numeric.mean() if method == "mean" else numeric.median()
        if pd.isna(value):
            raise ValueError("该字段没有可用于计算统计值的数据。")
        result[column] = numeric.fillna(value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有可用于计算众数的数据。")
        result[column] = series.fillna(modes.iloc[0])
    else:
        value = _parse_custom_value(str(method), series)
        result[column] = series.fillna(value)
    return result


def zscore_normalize(df, column, threshold=3.0):
    """Z-score 标准化：新增 {字段}_zscore 与 {字段}_outlier 列（|z| > threshold 为异常）。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = to_numeric_series(df, column)
    mean = float(values.mean())
    std = float(values.std(ddof=1))
    result = df.copy()
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=df.index)
    else:
        z = (values - mean) / std
    z = z.where(values.notna())
    result[f"{column}_zscore"] = z
    result[f"{column}_outlier"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result


def handle_outliers(df, column, method="mark", detector="iqr", threshold=3.0):
    """异常值处理。

    detector: "iqr" 或 "zscore"
    method:
      - "mark"：新增 {字段}_outlier 标记列
      - "nan"：异常值替换为空值
      - "clip"：异常值截断到边界值
      - "mean" / "median"：异常值替换为非异常值的均值/中位数
    """
    values = to_numeric_series(df, column)
    if detector == "iqr":
        lower, upper = iqr_bounds(values)
    elif detector == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        mean = float(values.mean())
        std = float(values.std(ddof=1))
        if pd.isna(std) or std == 0:
            std = 0.0
        lower, upper = mean - threshold * std, mean + threshold * std
    else:
        raise ValueError("异常检测方法仅支持 iqr 或 zscore。")

    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    result = df.copy()

    if method == "mark":
        result[f"{column}_outlier"] = mask
    elif method == "nan":
        result[column] = values.mask(mask)
    elif method == "clip":
        result[column] = values.clip(lower, upper)
    elif method in ("mean", "median"):
        normal = values[~mask].dropna()
        if normal.empty:
            raise ValueError("没有非异常值可用于计算替换值。")
        fill = normal.mean() if method == "mean" else normal.median()
        result[column] = values.mask(mask, fill)
    else:
        raise ValueError("异常值处理方式不支持。")
    return result
