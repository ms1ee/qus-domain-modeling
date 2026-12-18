"""Data format transformations: row-to-column aggregation and column-to-row (row-by-row) conversion."""

import pandas as pd

from analysis import require_column

TEXT_MARKS = {"single": "'", "double": '"', "none": ""}


def _as_text(value):
    return "" if pd.isna(value) else str(value)


def _wrap(text, text_mark):
    if text_mark not in TEXT_MARKS:
        raise ValueError(f"不支持的文本标记方式：{text_mark}")
    mark = TEXT_MARKS[text_mark]
    return f"{mark}{text}{mark}"


def row_to_column(df, key_column, value_column, delimiter=",", connector=":", prefix="", suffix=""):
    """
    Row-to-column conversion by aggregation key.
    For each distinct key, the value column is aggregated into one cell:
      '聚合值'  = items (prefix + value + suffix) joined by delimiter
      '转换结果' = key + connector + 聚合值
    Returns a DataFrame with columns [key_column, '聚合值', '转换结果'].
    """
    require_column(df, key_column)
    require_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=True):
        items = [f"{prefix}{_as_text(v)}{suffix}" for v in group[value_column] if pd.notna(v)]
        aggregated = delimiter.join(items)
        rows.append({
            key_column: key,
            "聚合值": aggregated,
            "转换结果": f"{key}{connector}{aggregated}",
        })
    return pd.DataFrame(rows, columns=[key_column, "聚合值", "转换结果"])


def column_to_row(df, columns, delimiter=",", connector=":", prefix="", suffix="", text_mark="none"):
    """
    Column-to-row conversion (row-by-row mode).
    Each row becomes one text string: items '列名{connector}{marked(prefix+value+suffix)}'
    joined by delimiter. text_mark: single | double | none.
    Returns a DataFrame with a single column '转换结果'.
    """
    columns = list(columns)
    if not columns:
        raise ValueError("请至少选择一个参与转换的字段。")
    for col in columns:
        require_column(df, col)
    outputs = []
    for _, row in df.iterrows():
        items = []
        for col in columns:
            text = f"{prefix}{_as_text(row[col])}{suffix}"
            items.append(f"{col}{connector}{_wrap(text, text_mark)}")
        outputs.append(delimiter.join(items))
    return pd.DataFrame({"转换结果": outputs}, index=df.index)
