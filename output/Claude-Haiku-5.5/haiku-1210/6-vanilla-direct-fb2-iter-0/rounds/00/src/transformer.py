"""数据格式操作之行列转换模块：行转列（聚合）与列转行（拆分），支持连接符、前后缀与文本标记。"""
from __future__ import annotations

import pandas as pd

CANDIDATE_DELIMITERS = [",", ";", " ", "\t"]
QUOTE_MODES = ("none", "single", "double")


def detect_delimiter(series: pd.Series) -> str:
    """自动识别字段中最常见的分隔符（逗号 / 分号 / 空格 / Tab）。"""
    sample = series.dropna().astype(str).head(500)
    best, best_count = ",", 0
    for candidate in CANDIDATE_DELIMITERS:
        count = sum(text.count(candidate) for text in sample)
        if count > best_count:
            best, best_count = candidate, count
    return best


def split_values(value, delimiter: str) -> list[str]:
    """按分隔符拆分单元格内容，去除空白项。"""
    if value is None or pd.isna(value):
        return []
    text = str(value)
    parts = text.split() if delimiter == " " else text.split(delimiter)
    return [p.strip() for p in parts if p.strip() != ""]


def _mark(text: str, quote: str) -> str:
    if quote == "single":
        return f"'{text}'"
    if quote == "double":
        return f'"{text}"'
    return text


def row_to_column(
    df: pd.DataFrame,
    key_columns: list,
    value_column: str,
    connector: str = ", ",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """行转列：按关键字段分组，将值字段的多行值用连接符合并为一行。"""
    if not key_columns:
        raise ValueError("请至少选择一个聚合关键字段。")
    for col in list(key_columns) + [value_column]:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为聚合关键字段。")
    columns = list(key_columns) + [value_column]
    work = df[columns].dropna(subset=[value_column])
    if work.empty:
        return pd.DataFrame(columns=columns)

    def _join(values: pd.Series) -> str:
        return connector.join(f"{prefix}{x}{suffix}" for x in values.astype(str))

    grouped = work.groupby(list(key_columns), sort=False, dropna=False)[value_column]
    result = grouped.apply(_join).reset_index()
    result.columns = columns
    return result


def column_to_row(
    df: pd.DataFrame,
    column: str,
    delimiter: str | None = None,
    quote: str = "none",
    prefix: str = "",
    suffix: str = "",
) -> pd.DataFrame:
    """列转行：按分隔符将单元格拆分为多行，可选择文本标记（单引号 / 双引号 / 不加引号）。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记模式无效。")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    columns = list(df.columns)
    records = []
    for _, row in df.iterrows():
        for item in split_values(row[column], delimiter):
            record = {c: row[c] for c in columns}
            record[column] = _mark(f"{prefix}{item}{suffix}", quote)
            records.append(record)
    return pd.DataFrame(records, columns=columns)
