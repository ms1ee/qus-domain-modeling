"""Row-column transformations: aggregation (row-to-column) and expansion (column-to-row)."""
import pandas as pd

from models import DelimiterConfig

DELIMITER_OPTIONS = {",": "逗号(,)", ";": "分号(;)", " ": "空格( )", "\t": "Tab制表符"}
COMMON_DELIMITERS = [",", ";", "\t", " "]
QUALIFIER_MODES = {
    "none": "不加引号",
    "double": "双引号 (\"text\")",
    "single": "单引号 ('text')",
    "minimal": "仅必要时加双引号",
    "all": "全部加双引号",
}
MERGED_COLUMN_NAME = "合并结果"


def detect_delimiter(series: pd.Series) -> str:
    """Automatically recognize the delimiter used in a text column."""
    sample = series.dropna().astype(str).head(500)
    sample = sample[sample.str.strip() != ""]
    if sample.empty:
        raise ValueError("无法识别分隔符：字段没有有效内容。")
    best, best_ratio = None, 0.0
    for delimiter in COMMON_DELIMITERS:
        ratio = float(sample.str.contains(delimiter, regex=False).mean())
        if ratio > best_ratio:
            best, best_ratio = delimiter, ratio
    if best is None or best_ratio < 0.5:
        raise ValueError("无法自动识别分隔符，请手动指定分隔符。")
    return best


def _quote(text: str, mode: str, delimiter: str) -> str:
    if mode == "none":
        return text
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode in ("double", "all"):
        return '"' + text.replace('"', '""') + '"'
    if mode == "minimal":
        if any(ch in text for ch in ('"', delimiter, "\n", "\r")):
            return '"' + text.replace('"', '""') + '"'
        return text
    raise ValueError(f"不支持的文本标记模式：{mode}")


def row_to_column(df: pd.DataFrame, key, value_columns: list, config: DelimiterConfig,
                  merge_values: bool = False) -> pd.DataFrame:
    """Aggregate rows by key. Values of each group are joined with config.connector,
    each wrapped by config.prefix / config.suffix. When merge_values is True, the
    aggregated columns are merged into one column joined by config.delimiter."""
    if key not in df.columns:
        raise ValueError(f"聚合字段“{key}”不存在。")
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for col in value_columns:
        if col not in df.columns:
            raise ValueError(f"值字段“{col}”不存在。")
        if col == key:
            raise ValueError("值字段不能与聚合字段相同。")

    rows = []
    for key_value, subset in df.groupby(key, sort=False, dropna=False):
        segments = []
        for col in value_columns:
            items = [f"{config.prefix}{v}{config.suffix}" for v in subset[col].dropna().astype(str)]
            segments.append(config.connector.join(items))
        row = {key: key_value}
        if merge_values:
            row[MERGED_COLUMN_NAME] = config.delimiter.join(segments)
        else:
            for col, segment in zip(value_columns, segments):
                row[col] = segment
        rows.append(row)

    columns = [key] + ([MERGED_COLUMN_NAME] if merge_values else list(value_columns))
    return pd.DataFrame(rows, columns=columns)


def column_to_row(df: pd.DataFrame, column, config: DelimiterConfig, qualifier: str = "none") -> pd.DataFrame:
    """Split a column by config.delimiter and expand each item into its own row.
    Each item is wrapped by prefix/suffix and then quoted according to qualifier."""
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")
    if qualifier not in QUALIFIER_MODES:
        raise ValueError("文本标记模式无效。")
    if not config.delimiter:
        raise ValueError("分隔符不能为空。")

    records = []
    for _, row in df.iterrows():
        raw = row[column]
        if pd.isna(raw):
            records.append(row.to_dict())
            continue
        items = [p.strip() for p in str(raw).split(config.delimiter)]
        items = [p for p in items if p]
        if not items:
            records.append(row.to_dict())
            continue
        for item in items:
            record = row.to_dict()
            record[column] = _quote(f"{config.prefix}{item}{config.suffix}", qualifier, config.delimiter)
            records.append(record)
    return pd.DataFrame(records, columns=df.columns)
