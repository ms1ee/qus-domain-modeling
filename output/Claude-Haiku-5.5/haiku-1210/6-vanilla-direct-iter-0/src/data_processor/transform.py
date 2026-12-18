"""Row-column transformation: row-to-column aggregation and column-to-row expansion."""

import pandas as pd

DELIMITERS = {
    "comma": ",",
    "semicolon": ";",
    "space": " ",
    "tab": "\t",
    "fullwidth_comma": "，",
    "fullwidth_semicolon": "；",
}

QUOTE_MODES = {"none": "", "single": "'", "double": '"'}

_CANDIDATE_DELIMITERS = [",", ";", " ", "\t", "，", "；"]


def _check_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(str(c) for c in missing)}")


def detect_delimiter(series):
    """Automatically recognise the most frequent delimiter in a text column.

    Returns the delimiter character, or None if no candidate delimiter is found.
    """
    values = series.dropna().astype(str)
    if values.empty:
        return None
    best, best_score = None, 0.0
    for delim in _CANDIDATE_DELIMITERS:
        score = values.str.contains(delim, regex=False).mean()
        if score > best_score:
            best, best_score = delim, score
    return best


def row_to_column(df, key_columns, value_column, connector=", ", prefix="", suffix=""):
    """Aggregate value_column per key group into one row per key.

    Values inside each group are wrapped with prefix/suffix and joined with connector.
    """
    if isinstance(key_columns, str):
        key_columns = [key_columns]
    key_columns = list(key_columns)
    if not key_columns:
        raise ValueError("请至少选择一个聚合键字段。")
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为聚合键字段。")
    _check_columns(df, key_columns + [value_column])

    work = df[key_columns + [value_column]].copy()
    work["__value__"] = work[value_column].map(
        lambda v: None if pd.isna(v) else f"{prefix}{v}{suffix}"
    )
    grouped = work.groupby(key_columns, sort=False, dropna=False)["__value__"]
    aggregated = grouped.agg(lambda s: connector.join(x for x in s if x is not None))
    result = aggregated.reset_index().rename(columns={"__value__": value_column})
    return result


def column_to_row(df, column, delimiter=None, quote="none", prefix="", suffix="",
                  strip_items=True):
    """Expand each cell of column into multiple rows split by delimiter.

    delimiter=None triggers automatic detection. quote is one of 'none', 'single', 'double'.
    """
    _check_columns(df, [column])
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记模式无效，可选：none、single、double。")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
        if delimiter is None:
            raise ValueError("无法自动识别分隔符，请手动指定分隔符。")
    if delimiter == "":
        raise ValueError("分隔符不能为空。")

    mark = QUOTE_MODES[quote]

    def expand(cell):
        if pd.isna(cell):
            return [cell]
        items = str(cell).split(delimiter)
        if strip_items:
            items = [item.strip() for item in items]
        items = [item for item in items if item != ""]
        if not items:
            return [cell]
        return [f"{mark}{prefix}{item}{suffix}{mark}" for item in items]

    work = df.copy()
    work[column] = work[column].map(expand)
    return work.explode(column, ignore_index=True)
