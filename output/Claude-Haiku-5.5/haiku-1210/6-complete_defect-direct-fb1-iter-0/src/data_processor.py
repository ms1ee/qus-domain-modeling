"""数据处理模块：缺失值统计、删除与填充。"""

import pandas as pd

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero", "drop")


def _check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def handle_missing_values_fill(df, column, method):
    """对指定字段的缺失值进行处理，返回处理后的 DataFrame（原数据不被修改）。

    method 可选值：
      mean    - 均值填充（仅数值字段）
      median  - 中位数填充（仅数值字段）
      mode    - 众数填充
      ffill   - 前向填充
      bfill   - 后向填充
      zero    - 填充为 0（数值字段）或空字符串（其他字段）
      drop    - 删除该字段缺失的记录
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}，可选值为 {', '.join(FILL_METHODS)}")

    result = df.copy()
    series = result[column]
    is_numeric = pd.api.types.is_numeric_dtype(series)

    if method == "drop":
        return result[series.notna()]

    if method == "mean":
        if not is_numeric:
            raise ValueError("均值填充仅适用于数值字段。")
        filled = series.fillna(series.mean())
    elif method == "median":
        if not is_numeric:
            raise ValueError("中位数填充仅适用于数值字段。")
        filled = series.fillna(series.median())
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            return result
        filled = series.fillna(modes.iloc[0])
    elif method == "ffill":
        filled = series.ffill()
    elif method == "bfill":
        filled = series.bfill()
    else:  # zero
        filled = series.fillna(0 if is_numeric else "")

    result[column] = filled
    return result


def missing_statistics(df):
    """缺失值统计：按字段与按记录两个维度。

    返回字典：
      total_rows        - 总记录数
      by_field          - DataFrame(字段名, 缺失数, 缺失比例)
      rows_with_missing - 含缺失值的记录数
      record_missing    - DataFrame(行号, 缺失字段数)，行号从 1 开始
    """
    total = len(df)
    missing_counts = df.isna().sum()
    by_field = pd.DataFrame({
        "字段名": list(df.columns),
        "缺失数": [int(v) for v in missing_counts.values],
    })
    by_field["缺失比例"] = by_field["缺失数"] / total if total else 0.0

    per_row = df.isna().sum(axis=1)
    rows = [(i + 1, int(v)) for i, v in enumerate(per_row.values) if v > 0]
    record_missing = pd.DataFrame(rows, columns=["行号", "缺失字段数"])
    return {
        "total_rows": total,
        "by_field": by_field,
        "rows_with_missing": int(len(rows)),
        "record_missing": record_missing,
    }


def drop_missing(df, columns=None, how="any"):
    """删除含缺失值的记录。columns 为 None 时针对全部字段。how 取 'any' 或 'all'。"""
    if how not in ("any", "all"):
        raise ValueError("how 参数只能为 'any' 或 'all'。")
    if columns is not None:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns, how=how).copy()
