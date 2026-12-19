"""Row-column transformation: row-to-column aggregation and row-by-row text conversion."""

import pandas as pd

MARK_CHARS = {"none": "", "single": "'", "double": '"'}


def _to_text(value) -> str:
    return "" if pd.isna(value) else str(value)


def row_to_column(df: pd.DataFrame, key_column: str, value_columns,
                  delimiter: str = ",", connector: str = ", ", prefix: str = "",
                  suffix: str = "", output_column: str = "合并结果") -> pd.DataFrame:
    """Row-to-column conversion.

    Rows sharing the same key are aggregated into one cell:
    - the value columns of one row are joined by `delimiter`;
    - each row element is wrapped by `prefix` and `suffix`;
    - the elements of the same key are joined by `connector`.
    """
    if isinstance(value_columns, str):
        value_columns = [value_columns]
    value_columns = list(value_columns)
    if key_column not in df.columns:
        raise KeyError(f"字段不存在: {key_column}")
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    missing = [c for c in value_columns if c not in df.columns]
    if missing:
        raise KeyError(f"字段不存在: {missing}")
    if key_column in value_columns:
        raise ValueError("聚合键字段不能同时作为值字段。")
    if df.empty:
        return pd.DataFrame(columns=[key_column, output_column])

    items = [delimiter.join(_to_text(v) for v in row)
             for row in df[value_columns].itertuples(index=False, name=None)]
    work = pd.DataFrame({"__key": df[key_column].to_numpy(), "__item": items})
    grouped = work.groupby("__key", sort=False, dropna=False)["__item"]
    merged = grouped.apply(lambda s: connector.join(f"{prefix}{x}{suffix}" for x in s))
    result = merged.reset_index()
    result.columns = [key_column, output_column]
    return result


def column_to_row(df: pd.DataFrame, columns, connector: str = ", ", prefix: str = "",
                  suffix: str = "", mark: str = "none",
                  output_column: str = "行文本") -> pd.DataFrame:
    """Column-to-row conversion (row-by-row mode).

    Each row of the selected columns becomes one text value. Every value is
    wrapped by prefix/suffix and by the text mark (none, single or double
    quote); items are joined by `connector`.
    """
    if mark not in MARK_CHARS:
        raise ValueError(f"不支持的文本标记方式: {mark}")
    columns = list(columns)
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise KeyError(f"字段不存在: {missing}")
    if not columns:
        raise ValueError("请至少选择一个字段。")
    quote = MARK_CHARS[mark]
    texts = []
    for row in df[columns].itertuples(index=False, name=None):
        items = [f"{quote}{prefix}{_to_text(v)}{suffix}{quote}" for v in row]
        texts.append(connector.join(items))
    return pd.DataFrame({output_column: texts}, index=df.index)
