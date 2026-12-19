"""Row-column transformation: row-to-column pivoting and column-to-row splitting."""
import pandas as pd

DELIMITER_CHARS = {"comma": ",", "semicolon": ";", "space": " ", "tab": "\t"}
QUOTE_MODES = ("none", "all", "minimal", "nonnumeric")


def detect_delimiter(series):
    """Automatically recognize the most frequent delimiter (comma/semicolon/space/Tab)."""
    candidates = {",": 0, ";": 0, " ": 0, "\t": 0}
    for text in series.dropna().astype(str):
        for ch in candidates:
            candidates[ch] += text.count(ch)
    best = max(candidates, key=candidates.get)
    if candidates[best] == 0:
        raise ValueError("无法自动识别分隔符，请手动指定（逗号/分号/空格/Tab）。")
    return best


def _resolve_delimiter(series, delimiter):
    if delimiter == "auto":
        return detect_delimiter(series)
    if delimiter not in DELIMITER_CHARS:
        raise ValueError(f"不支持的分隔符：{delimiter}")
    return DELIMITER_CHARS[delimiter]


def _split_text(text, sep):
    parts = text.split() if sep == " " else text.split(sep)
    return [p.strip() for p in parts if p.strip() != ""]


def _quote(item, sep, mode):
    quoted = '"' + item.replace('"', '""') + '"'
    if mode == "none":
        return item
    if mode == "all":
        return quoted
    if mode == "minimal":
        if sep in item or '"' in item or "\n" in item:
            return quoted
        return item
    try:
        float(item)
        return item
    except ValueError:
        return quoted


def row_to_column(df, key_columns, value_column, prefix="", suffix="", connector="_"):
    """Row-to-column conversion.

    Rows sharing the same key values are merged into one row; the values of
    value_column are spread into columns named '<value_column><connector><index>'.
    prefix / suffix are added around each value.
    """
    if not key_columns:
        raise ValueError("请至少指定一个聚合字段。")
    for col in list(key_columns) + [value_column]:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为聚合字段。")
    records = []
    for key, group in df.groupby(list(key_columns), sort=False, dropna=False):
        keys = key if isinstance(key, tuple) else (key,)
        row = dict(zip(key_columns, keys))
        for i, value in enumerate(group[value_column].tolist(), start=1):
            row[f"{value_column}{connector}{i}"] = (
                value if pd.isna(value) else f"{prefix}{value}{suffix}")
        records.append(row)
    if not records:
        return pd.DataFrame(columns=list(key_columns))
    return pd.DataFrame(records)


def column_to_row(df, column, delimiter="auto", quote_mode="none",
                  prefix="", suffix="", connector=" ", merge=False):
    """Column-to-row (row-by-row) conversion.

    Each cell of `column` is split by the delimiter; every item becomes its own row
    (other columns are repeated). If merge is True, the items of one cell are joined
    back into a single cell using `connector`.
    quote_mode: none / all / minimal (only when needed) / nonnumeric (quote non-numbers).
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    sep = _resolve_delimiter(df[column], delimiter)
    records = []
    for _, row in df.iterrows():
        base = row.to_dict()
        value = row[column]
        if pd.isna(value):
            records.append(base)
            continue
        items = _split_text(str(value), sep)
        if not items:
            records.append(base)
            continue
        formatted = [f"{prefix}{_quote(item, sep, quote_mode)}{suffix}" for item in items]
        if merge:
            base[column] = connector.join(formatted)
            records.append(base)
        else:
            for text in formatted:
                new_row = dict(base)
                new_row[column] = text
                records.append(new_row)
    return pd.DataFrame(records, columns=list(df.columns))
