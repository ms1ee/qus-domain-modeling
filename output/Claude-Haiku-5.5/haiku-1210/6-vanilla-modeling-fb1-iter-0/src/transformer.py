"""Row-column transformation: aggregate rows into one value per key, and split values into rows."""
import pandas as pd

DELIMITER_NAMES = {",": "逗号", ";": "分号", " ": "空格", "\t": "Tab制表符"}
TEXT_MARKS = {"single": "'", "double": '"', "none": ""}


def detect_delimiter(series: pd.Series) -> str:
    """Automatically recognize the most frequent delimiter (comma/semicolon/space/Tab)."""
    counts = {delimiter: 0 for delimiter in DELIMITER_NAMES}
    for value in series.dropna().astype(str):
        for delimiter in counts:
            counts[delimiter] += value.count(delimiter)
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def row_to_column(df: pd.DataFrame, key_columns: list, value_column: str,
                  connector: str = "", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-to-column conversion: group by key fields and join the values of value_column
    with the connector, adding prefix/suffix to each value."""
    if not key_columns:
        raise ValueError("请至少指定一个聚合关键字段。")
    if value_column in key_columns:
        raise ValueError("值字段不能与聚合关键字段相同。")

    def _join(values):
        items = [f"{prefix}{value}{suffix}" for value in values if pd.notna(value)]
        return connector.join(items)

    grouped = (
        df[key_columns + [value_column]]
        .groupby(key_columns, sort=False, dropna=False)[value_column]
        .apply(_join)
    )
    return grouped.reset_index()


def column_to_row(df: pd.DataFrame, column: str, delimiter: str, connector: str = "",
                  prefix: str = "", suffix: str = "", text_marking: str = "none") -> pd.DataFrame:
    """Column-to-row conversion: split each cell by the delimiter into separate rows.
    Each item gets the text marking (single/double quote/none) and prefix/suffix.
    If a connector is given, an extra column '<column>_连接' holds the items joined by the connector."""
    if text_marking not in TEXT_MARKS:
        raise ValueError("不支持的文本标记方式。")
    quote = TEXT_MARKS[text_marking]
    joined_column = f"{column}_连接"
    output_columns = list(df.columns) + ([joined_column] if connector else [])
    rows = []
    for _, row in df.iterrows():
        raw = row[column]
        if pd.isna(raw):
            items = [raw]
        else:
            items = [part.strip() for part in str(raw).split(delimiter) if part.strip()]
            if not items:
                items = [raw]
        formatted = []
        for item in items:
            if pd.isna(item):
                formatted.append(item)
            else:
                formatted.append(f"{prefix}{quote}{item}{quote}{suffix}")
        joined = connector.join(str(item) for item in formatted) if connector else None
        for item in formatted:
            new_row = row.to_dict()
            new_row[column] = item
            if connector:
                new_row[joined_column] = joined
            rows.append(new_row)
    return pd.DataFrame(rows, columns=output_columns)
