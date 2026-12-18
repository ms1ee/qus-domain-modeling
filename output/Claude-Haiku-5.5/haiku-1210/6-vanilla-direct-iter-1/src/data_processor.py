"""Missing value handling, Z-score transformation and outlier processing."""

import pandas as pd

import analysis

FILL_METHODS = ("mean", "median", "mode")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "replace", "delete")


def get_missing_statistics(df):
    """Return (field_stats DataFrame, record_stats dict)."""
    total = len(df)
    missing = df.isna().sum()
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": missing.values.astype(int),
        "缺失比例(%)": [round(int(v) / total * 100, 2) if total else 0.0 for v in missing.values],
    })
    row_missing = df.isna().sum(axis=1)
    rows_with_missing = int((row_missing > 0).sum())
    record_stats = {
        "总记录数": total,
        "含缺失值的记录数": rows_with_missing,
        "完整记录数": total - rows_with_missing,
        "含缺失值记录比例(%)": round(rows_with_missing / total * 100, 2) if total else 0.0,
    }
    return field_stats, record_stats


def drop_missing_rows(df, columns=None):
    """Delete records containing missing values (in the given columns, or in any column)."""
    if columns:
        missing_cols = [c for c in columns if c not in df.columns]
        if missing_cols:
            raise ValueError(f"字段不存在：{missing_cols}")
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: "mean" | "median" | "mode" | "custom:<value>"
    Returns the filled DataFrame (a copy).
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not isinstance(method, str):
        raise ValueError("填充方法必须是字符串。")
    series = df[column]
    out = df.copy()
    if method.startswith("custom:"):
        raw = method[len("custom:"):]
        if raw == "":
            raise ValueError("自定义填充值不能为空。")
        value = raw
        if analysis.is_numeric_series(series):
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError("数值字段的自定义填充值必须是数字。") from exc
        out[column] = series.fillna(value)
    elif method in ("mean", "median"):
        if not analysis.is_numeric_series(series):
            raise ValueError("均值/中位数填充仅适用于数值字段。")
        if series.dropna().empty:
            raise ValueError("该字段没有有效数据，无法计算统计量。")
        fill_value = series.mean() if method == "mean" else series.median()
        out[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效数据，无法计算众数。")
        out[column] = series.fillna(modes.iloc[0])
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    return out


def zscore_transform(df, column, new_column=None, threshold=3.0):
    """Add a Z-score standardised column and a flag column for |z| > threshold."""
    analysis.check_numeric_column(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须为正数。")
    series = df[column]
    std = series.std()
    if pd.isna(std) or std == 0:
        raise ValueError("该字段标准差为0，无法进行Z-score标准化。")
    mean = series.mean()
    z_values = (series - mean) / std
    new_column = new_column or f"{column}_zscore"
    out = df.copy()
    out[new_column] = z_values.round(6)
    out[f"{new_column}_超阈值"] = (z_values.abs() > threshold).fillna(False).astype(bool)
    return out


def handle_outliers(df, column, method="iqr", action="mark", threshold=3.0):
    """Detect outliers (IQR or Z-score) and mark, replace or delete them.

    Returns (DataFrame, number_of_outliers).
    """
    analysis.check_numeric_column(df, column)
    series = df[column]
    if method == "iqr":
        _, _, _, lower, upper = analysis.get_iqr_bounds(series)
        mask = (series < lower) | (series > upper)
    elif method == "zscore":
        std = series.std()
        if pd.isna(std) or std == 0:
            raise ValueError("该字段标准差为0，无法计算Z-score。")
        z_values = (series - series.mean()) / std
        mask = z_values.abs() > threshold
    else:
        raise ValueError(f"不支持的异常值检测方法：{method}")
    mask = mask.fillna(False).astype(bool)
    count = int(mask.sum())

    out = df.copy()
    if action == "mark":
        out[f"{column}_异常标记"] = mask
    elif action == "replace":
        normal = series[~mask].dropna()
        if normal.empty:
            raise ValueError("没有可用于替换的非异常值。")
        out.loc[mask, column] = float(normal.median())
    elif action == "delete":
        out = out[~mask].reset_index(drop=True)
    else:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    return out, count
