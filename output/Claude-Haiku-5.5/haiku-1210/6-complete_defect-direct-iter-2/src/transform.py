"""Row-column transformation: row-to-column aggregation and column-to-row merging."""
import pandas as pd

DELIMITER_CHOICES = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("竖线 |", "|"),
    ("空格", " "),
    ("换行符", "\n"),
    ("制表符", "\t"),
]
QUOTE_CHOICES = [
    ("单引号 '", "single"),
    ("双引号 \"", "double"),
    ("不加标记", "none"),
]
QUOTE_MARKS = {"single": "'", "double": '"', "none": ""}
KEY_VALUE_COLUMN = "键值合并结果"
ROW_RESULT_COLUMN = "合并结果"


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _check_columns(df, *columns):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame")
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")


def row_to_column(df, key_column, value_column, delimiter=",", connector="",
                  prefix="", suffix=""):
    """Aggregate values of value_column by key_column.

    Each value is wrapped as prefix + value + suffix; the wrapped values of
    one key are joined by delimiter. The output has the key column and the
    joined text column; connector is inserted between the key and the joined
    text in the combined column.
    """
    _check_columns(df, key_column, value_column)
    if key_column == value_column:
        raise ValueError("关键字段与数值字段不能相同")
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=True):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column]
                 if not _is_missing(v)]
        joined = delimiter.join(items)
        rows.append({
            key_column: key,
            value_column: joined,
            KEY_VALUE_COLUMN: f"{key}{connector}{joined}",
        })
    return pd.DataFrame(rows, columns=[key_column, value_column, KEY_VALUE_COLUMN])


def column_to_row(df, columns, delimiter=",", connector="", prefix="", suffix="",
                  quote_mode="none", include_labels=True):
    """Row-by-row merge of selected columns into one text per record.

    Each non-missing value is wrapped as prefix + quote + value + quote + suffix.
    When include_labels is True each item is written as field_name + connector
    + wrapped value. Items of one record are joined by delimiter.
    """
    _check_columns(df, *columns)
    if quote_mode not in QUOTE_MARKS:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    mark = QUOTE_MARKS[quote_mode]
    results = []
    for _, row in df.iterrows():
        parts = []
        for col in columns:
            value = row[col]
            if _is_missing(value):
                continue
            wrapped = f"{prefix}{mark}{value}{mark}{suffix}"
            parts.append(f"{col}{connector}{wrapped}" if include_labels else wrapped)
        results.append(delimiter.join(parts))
    return pd.DataFrame({ROW_RESULT_COLUMN: results})
