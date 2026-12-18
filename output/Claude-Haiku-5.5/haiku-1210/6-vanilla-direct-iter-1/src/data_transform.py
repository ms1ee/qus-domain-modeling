"""Row-to-column (aggregation) and column-to-row (split) transformations."""

import pandas as pd

DELIMITER_OPTIONS = [(",", "逗号"), (";", "分号"), (" ", "空格"), ("\t", "制表符")]
QUOTE_OPTIONS = [("none", "不加标记"), ("single", "单引号"), ("double", "双引号")]


def detect_delimiter(values):
    """Automatically recognise the most frequent common delimiter in text values."""
    counts = {delim: 0 for delim, _ in DELIMITER_OPTIONS}
    for value in values:
        if isinstance(value, str):
            for delim in counts:
                counts[delim] += value.count(delim)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def delimiter_label(delim):
    return dict(DELIMITER_OPTIONS).get(delim, repr(delim))


def split_value(value, delimiter):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return []
    return [part.strip() for part in str(value).split(delimiter) if part.strip()]


def apply_quote(text, quote):
    if quote == "single":
        return f"'{text}'"
    if quote == "double":
        return f'"{text}"'
    if quote == "none":
        return text
    raise ValueError("不支持的文本标记方式。")


def row_to_column(df, key_columns, value_column, connector=",", prefix="", suffix=""):
    """Aggregate rows sharing the same key(s) into one row; values are joined by connector."""
    if not key_columns:
        raise ValueError("请至少选择一个聚合键字段。")
    key_columns = list(key_columns)
    missing = [c for c in key_columns + [value_column] if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{missing}")
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为聚合键字段。")
    work = df[key_columns + [value_column]].dropna(subset=[value_column]).copy()
    work["__value__"] = work[value_column].map(lambda v: f"{prefix}{v}{suffix}")
    result = (
        work.groupby(key_columns, sort=False, dropna=False)["__value__"]
        .agg(lambda items: connector.join(items))
        .reset_index()
    )
    return result.rename(columns={"__value__": value_column}).reset_index(drop=True)


def column_to_row(df, column, delimiter, prefix="", suffix="", quote="none", connector=None):
    """Split a text column into one row per item (row-by-row mode).

    Each item is decorated as prefix + quoted item + suffix. When connector is not None,
    an extra column '组合结果' holds all decorated items of the original row joined by it.
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    if quote not in dict(QUOTE_OPTIONS):
        raise ValueError("不支持的文本标记方式。")
    work = df.copy()

    def decorate_items(value):
        return [f"{prefix}{apply_quote(item, quote)}{suffix}"
                for item in split_value(value, delimiter)]

    split_items = work[column].map(decorate_items)
    if connector is not None:
        work["组合结果"] = split_items.map(lambda items: connector.join(items))
    work["__items__"] = split_items
    exploded = work.explode("__items__")
    exploded = exploded[exploded["__items__"].notna()]
    new_column = f"{column}_拆分"
    while new_column in exploded.columns:
        new_column += "_"
    exploded = exploded.rename(columns={"__items__": new_column})
    return exploded.reset_index(drop=True)
