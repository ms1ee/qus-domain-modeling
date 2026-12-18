"""Row-column transformation: row-to-column aggregation and column-to-row merging."""

import pandas as pd

COMBINED_COLUMN = "合并结果"
ROW_COLUMN = "转换结果"
ROW_DELIMITER = ","
TEXT_MARKS = {"none": "", "single": "'", "double": '"'}


def _check_columns(df, columns):
    for c in columns:
        if c not in df.columns:
            raise ValueError(f"字段 '{c}' 不存在")


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _wrap(value, prefix, suffix, mark):
    text = "" if _is_missing(value) else str(value)
    return f"{mark}{prefix}{text}{suffix}{mark}"


def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """Aggregate values of `value_column` for each key of `key_column`.

    Each value is wrapped with prefix/suffix; items are joined by
    (connector + delimiter). Output columns: [key_column, "合并结果"].
    """
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同")
    _check_columns(df, [key_column, value_column])
    if delimiter is None or delimiter == "":
        raise ValueError("分隔符不能为空")
    rows = []
    for key, group in df.groupby(key_column, sort=False):
        parts = [_wrap(v, prefix, suffix, "") for v in group[value_column]]
        rows.append({key_column: key, COMBINED_COLUMN: (connector + delimiter).join(parts)})
    return pd.DataFrame(rows, columns=[key_column, COMBINED_COLUMN])


def column_to_row(df, columns, text_mark="none", connector="", prefix="", suffix=""):
    """Row-by-row mode: for each record, merge the selected fields into one text line.

    The delimiter is always a comma. Each value may be wrapped in single quotes,
    double quotes, or no marks (text_mark: "none", "single", "double").
    Output column: "转换结果".
    """
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式只能是 none、single 或 double")
    if not columns:
        raise ValueError("请至少选择一个字段")
    _check_columns(df, columns)
    mark = TEXT_MARKS[text_mark]
    sep = connector + ROW_DELIMITER
    lines = []
    for _, row in df.iterrows():
        items = [_wrap(row[c], prefix, suffix, mark) for c in columns]
        lines.append(sep.join(items))
    return pd.DataFrame({ROW_COLUMN: lines}, columns=[ROW_COLUMN])
