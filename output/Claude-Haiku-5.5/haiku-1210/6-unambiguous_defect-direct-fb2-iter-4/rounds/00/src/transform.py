"""Row-column transformation: row-to-column aggregation / pivot and
column-to-row splitting with delimiter detection and text marking."""
import pandas as pd

from analysis import check_column

DELIMITER_OPTIONS = {"逗号": ",", "分号": ";", "空格": " ", "Tab": "\t"}
QUOTE_MODES = {
    "不加引号": "none",
    "全部加引号": "all",
    "仅文本加引号": "text",
    "按需加引号": "minimal",
}


def detect_delimiter(values):
    """Automatically recognise the most frequent delimiter (comma/semicolon/space/Tab)."""
    candidates = [",", ";", " ", "\t"]
    counts = {d: 0 for d in candidates}
    for value in values:
        text = str(value)
        for d in candidates:
            counts[d] += text.count(d)
    best = max(candidates, key=lambda d: counts[d])
    if counts[best] == 0:
        raise ValueError("无法自动识别分隔符，请手动指定分隔符。")
    return best


def _is_number(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def apply_text_marking(value, mode="none", quote='"'):
    """Wrap text with quotes according to the marking mode.

    mode: none | all | text (non-numeric only) | minimal (only when needed)
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return value
    if mode not in ("none", "all", "text", "minimal"):
        raise ValueError("文本标记模式无效。")
    if len(quote) != 1:
        raise ValueError("引号字符必须为单个字符。")
    text = str(value)
    if mode == "none":
        return text
    if mode == "all":
        need = True
    elif mode == "text":
        need = not _is_number(text)
    else:
        special = [",", ";", " ", "\t", quote, "\n"]
        need = any(ch in text for ch in special)
    if not need:
        return text
    escaped = text.replace(quote, quote * 2)
    return f"{quote}{escaped}{quote}"


def row_to_column(df, key_cols, value_col, pivot_col=None, connector=",",
                  prefix="", suffix="", quote_mode="none", quote='"'):
    """Row-to-column conversion.

    Without pivot_col: values of value_col are aggregated per key (joined by connector).
    With pivot_col: the distinct values of pivot_col become new columns.
    """
    key_cols = list(key_cols)
    if not key_cols:
        raise ValueError("请至少选择一个聚合关键字段。")
    if value_col in key_cols:
        raise ValueError("值字段不能与关键字段相同。")
    if pivot_col is not None and (pivot_col in key_cols or pivot_col == value_col):
        raise ValueError("透视字段不能与关键字段或值字段相同。")
    needed = key_cols + [value_col] + ([pivot_col] if pivot_col is not None else [])
    for col in needed:
        check_column(df, col)

    work = df[needed].copy()
    work = work[work[value_col].notna()].copy()
    work["__item"] = work[value_col].map(
        lambda v: apply_text_marking(f"{prefix}{v}{suffix}", quote_mode, quote)
    )
    group_keys = key_cols + ([pivot_col] if pivot_col is not None else [])
    aggregated = work.groupby(group_keys, sort=False)["__item"].agg(
        lambda x: connector.join(str(i) for i in x)
    )
    if pivot_col is not None:
        wide = aggregated.unstack(pivot_col).reset_index()
        wide.columns.name = None
        return wide
    return aggregated.reset_index().rename(columns={"__item": value_col})


def column_to_row(df, column, delimiter=None, prefix="", suffix="",
                  quote_mode="none", quote='"'):
    """Column-to-row conversion: split values by delimiter and expand into rows.

    delimiter=None enables automatic delimiter recognition.
    """
    check_column(df, column)
    series = df[column]
    if delimiter is None:
        delim = detect_delimiter(series.dropna().astype(str))
    else:
        delim = delimiter

    def _split(value):
        if pd.isna(value):
            return [None]
        text = str(value)
        parts = text.split() if delim == " " else [p.strip() for p in text.split(delim)]
        parts = [p for p in parts if p != ""]
        return parts if parts else [None]

    result = df.copy()
    result[column] = series.map(_split)
    result = result.explode(column, ignore_index=True)
    result[column] = result[column].map(
        lambda v: apply_text_marking(f"{prefix}{v}{suffix}", quote_mode, quote)
        if pd.notna(v) else None
    )
    return result
