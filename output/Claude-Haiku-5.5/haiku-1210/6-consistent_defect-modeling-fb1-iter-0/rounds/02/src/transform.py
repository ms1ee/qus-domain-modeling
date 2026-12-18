"""Row-column transformation module.

row_to_column: rows sharing the same aggregation key are merged into one row;
               their values (prefix + value + suffix) are joined with the chosen
               delimiter. Between consecutive items the optional connector is
               inserted before the delimiter (token = connector + delimiter).
column_to_row: each record's selected fields are merged into one text cell
               (row-by-row mode). The delimiter is always a comma. Each value
               gets the text marking (none/single/double quote) and optional
               prefix/suffix; items are joined by connector + ','.
"""

import pandas as pd

ROW_DELIMITER = ","
TEXT_MARKING_MODES = ("none", "single", "double")


def _check_columns(df, columns):
    missing = [str(c) for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(missing)}")


def _apply_marking(text, mode):
    if mode == "none":
        return text
    if mode == "single":
        return f"'{text}'"
    if mode == "double":
        return f'"{text}"'
    raise ValueError("文本标记方式仅支持 none、single、double。")


def _decorate(value, prefix, suffix):
    return f"{prefix}{value}{suffix}"


def _join_items(items, delimiter, connector):
    return f"{connector}{delimiter}".join(items)


def row_to_column(df, key_column, value_column, delimiter=",", connector="",
                  prefix="", suffix=""):
    """Aggregate values per key into one cell. Returns DataFrame with columns
    [key_column, '<value_column>_merged']."""
    _check_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同。")
    if delimiter == "":
        raise ValueError("分隔符不能为空。")
    output_name = f"{value_column}_merged"
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = [_decorate(v, prefix, suffix)
                 for v in group[value_column].dropna().tolist()]
        rows.append({key_column: key,
                     output_name: _join_items(items, delimiter, connector)})
    return pd.DataFrame(rows, columns=[key_column, output_name])


def column_to_row(df, columns, connector="", prefix="", suffix="",
                  text_marking="none"):
    """Merge selected fields of each record into one text cell (comma-delimited).
    Returns DataFrame with a single column 'row_text'."""
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, columns)
    if text_marking not in TEXT_MARKING_MODES:
        raise ValueError("文本标记方式仅支持 none、single、double。")
    combined = []
    for values in df[list(columns)].itertuples(index=False, name=None):
        items = []
        for v in values:
            text = "" if pd.isna(v) else str(v)
            items.append(_decorate(_apply_marking(text, text_marking), prefix, suffix))
        combined.append(_join_items(items, ROW_DELIMITER, connector))
    return pd.DataFrame({"row_text": combined}, columns=["row_text"])
