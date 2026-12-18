"""Row-column transformation module."""
import pandas as pd

TEXT_MARK_MODES = ("none", "single", "double")


def _check_columns(df, columns):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise KeyError("字段不存在: " + ", ".join(str(c) for c in missing))


def _check_delimiter(delimiter):
    if delimiter is None or delimiter == "":
        raise ValueError("分隔符不能为空")


def mark_text(value, mode):
    """Wrap a value with single quotes, double quotes, or nothing."""
    if mode not in TEXT_MARK_MODES:
        raise ValueError(f"不支持的文本标记方式: {mode}")
    text = "" if pd.isna(value) else str(value)
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    return text


def join_items(items, delimiter, connector="", prefix="", suffix=""):
    """Join items: each item is wrapped by prefix/suffix; separator = delimiter + connector."""
    _check_delimiter(delimiter)
    wrapped = [f"{prefix}{item}{suffix}" for item in items]
    return f"{delimiter}{connector}".join(wrapped)


def row_to_column(df, key_column, value_column, delimiter, connector="", prefix="", suffix=""):
    """Aggregate value_column per key_column; one output row per aggregation key."""
    _check_columns(df, [key_column, value_column])
    _check_delimiter(delimiter)
    out_column = f"{value_column}_合并"
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [str(v) for v in group[value_column].tolist() if not pd.isna(v)]
        rows.append({
            key_column: key,
            out_column: join_items(items, delimiter, connector, prefix, suffix),
        })
    return pd.DataFrame(rows, columns=[key_column, out_column])


def column_to_row(df, columns, delimiter, connector="", prefix="", suffix="", text_mark="none"):
    """Row-by-row mode: each row of the selected columns becomes one text value."""
    if not columns:
        raise ValueError("请至少选择一个字段")
    _check_columns(df, columns)
    _check_delimiter(delimiter)
    if text_mark not in TEXT_MARK_MODES:
        raise ValueError(f"不支持的文本标记方式: {text_mark}")
    texts = []
    for row in df[columns].itertuples(index=False, name=None):
        items = [mark_text(v, text_mark) for v in row]
        texts.append(join_items(items, delimiter, connector, prefix, suffix))
    return pd.DataFrame({"合并文本": texts}, columns=["合并文本"])
