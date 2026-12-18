"""行列转换模块：行转列（聚合）与列转行（按分隔符拆分）。"""
import re

import pandas as pd

DELIMITER_MAP = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
DELIMITER_CANDIDATES = [",", ";", " ", "\t"]
MARKING_MODES = {"none": "", "single": "'", "double": '"'}


def detect_delimiter(series):
    """自动识别字段中最常见的分隔符（逗号/分号/空格/Tab）。"""
    counts = {d: 0 for d in DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for d in counts:
            counts[d] += value.count(d)
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        raise ValueError("无法自动识别分隔符（逗号、分号、空格、Tab 均未出现）。")
    return best


def resolve_delimiter(delimiter, series):
    if delimiter == "auto":
        return detect_delimiter(series)
    if delimiter in DELIMITER_MAP:
        return DELIMITER_MAP[delimiter]
    if delimiter in DELIMITER_CANDIDATES:
        return delimiter
    raise ValueError(f"不支持的分隔符: {delimiter}")


def split_tokens(value, sep):
    """按分隔符拆分单元格内容，去除空白项。"""
    if pd.isna(value):
        return []
    parts = re.split(re.escape(sep), str(value))
    return [p.strip() for p in parts if p.strip()]


def row_to_column(df, key_column, value_columns, connector="", prefix="", suffix=""):
    """行转列：按聚合关键字段分组，将同组多行的值通过连接符合并为一行。"""
    if key_column not in df.columns:
        raise ValueError(f"聚合字段 '{key_column}' 不存在。")
    if not value_columns:
        raise ValueError("请至少选择一个需要转换的值字段。")
    for c in value_columns:
        if c not in df.columns:
            raise ValueError(f"值字段 '{c}' 不存在。")
        if c == key_column:
            raise ValueError("值字段不能与聚合字段相同。")

    def joiner(series):
        return connector.join(
            f"{prefix}{v}{suffix}" for v in series.dropna().astype(str)
        )

    grouped = df.groupby(key_column, sort=False, dropna=False)
    result = grouped[list(value_columns)].agg(joiner).reset_index()
    return result


def column_to_row(df, column, delimiter="auto", connector="", prefix="", suffix="", mark_mode="none"):
    """列转行：按分隔符将单元格拆分为多行，可附加前后缀与文本标记。
    新增 '<字段>_转换值' 列（每个拆分项一行）与 '<字段>_合并文本' 列（同一原始行的连接结果）。"""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    if mark_mode not in MARKING_MODES:
        raise ValueError(f"不支持的文本标记方式: {mark_mode}")
    sep = resolve_delimiter(delimiter, df[column])
    quote = MARKING_MODES[mark_mode]
    value_col = f"{column}_转换值"
    combined_col = f"{column}_合并文本"
    records = []
    for _, row in df.iterrows():
        tokens = split_tokens(row[column], sep)
        marked = [f"{quote}{prefix}{t}{suffix}{quote}" for t in tokens]
        combined = connector.join(marked)
        base = row.to_dict()
        if not marked:
            rec = dict(base)
            rec[value_col] = None
            rec[combined_col] = ""
            records.append(rec)
            continue
        for m in marked:
            rec = dict(base)
            rec[value_col] = m
            rec[combined_col] = combined
            records.append(rec)
    columns = list(df.columns) + [value_col, combined_col]
    return pd.DataFrame(records, columns=columns)
