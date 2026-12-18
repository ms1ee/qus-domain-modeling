"""Row-to-column and column-to-row transformations."""

from typing import Iterable, List, Optional

import pandas as pd

DELIMITER_CHARS = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
AUTO_DELIMITER_CANDIDATES = (",", ";", " ", "\t")
TEXT_MARK_CHARS = {"single": "'", "double": '"', "none": ""}


def detect_delimiter(values: pd.Series, sample_size: int = 200) -> Optional[str]:
    """Automatically recognize the most frequent delimiter (comma/semicolon/space/Tab).

    Returns None when no candidate delimiter is found.
    """
    texts = [str(v) for v in values.dropna().head(sample_size)]
    best: Optional[str] = None
    best_score = 0
    for candidate in AUTO_DELIMITER_CANDIDATES:
        score = sum(text.count(candidate) for text in texts)
        if score > best_score:
            best, best_score = candidate, score
    return best


def _split_items(value, delimiter: str) -> List[str]:
    return [part.strip() for part in str(value).split(delimiter) if part.strip() != ""]


def row_to_column(df: pd.DataFrame, key_column: str, value_columns: Iterable[str],
                  connector: str = ", ", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-to-column aggregation: one output row per key; values of each value column are
    joined with `connector`, each item wrapped with `prefix` and `suffix`."""
    value_columns = list(value_columns)
    if key_column not in df.columns:
        raise ValueError(f"聚合关键字段 '{key_column}' 不存在。")
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for column in value_columns:
        if column not in df.columns:
            raise ValueError(f"值字段 '{column}' 不存在。")
        if column == key_column:
            raise ValueError("值字段不能与聚合关键字段相同。")

    def _join(series: pd.Series) -> str:
        items = [f"{prefix}{value}{suffix}" for value in series.dropna().tolist()]
        return connector.join(items)

    grouped = df.groupby(key_column, sort=False)
    aggregated = pd.DataFrame({column: grouped[column].agg(_join) for column in value_columns})
    return aggregated.reset_index()


def column_to_row(df: pd.DataFrame, column: str, delimiter: str, text_mark: str = "none",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Column-to-row conversion: split the column value by delimiter into separate rows.

    Other columns are repeated for each produced row. Each item is wrapped by the chosen
    text marking ('single', 'double' or 'none') and the given prefix/suffix.
    """
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    if text_mark not in TEXT_MARK_CHARS:
        raise ValueError("文本标记方式无效。")
    mark = TEXT_MARK_CHARS[text_mark]
    columns = list(df.columns)
    records = []
    for row in df.to_dict("records"):
        raw = row[column]
        if pd.isna(raw):
            items: List[Optional[str]] = [None]
        else:
            parts = _split_items(raw, delimiter)
            items = parts if parts else [None]
        for item in items:
            new_row = dict(row)
            if item is None:
                new_row[column] = None
            else:
                new_row[column] = f"{prefix}{mark}{item}{mark}{suffix}"
            records.append(new_row)
    return pd.DataFrame(records, columns=columns)
