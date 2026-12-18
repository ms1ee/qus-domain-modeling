"""行列转换：行转列（分组聚合）与列转行（按分隔符拆分为多行）。"""
import pandas as pd

DELIMITERS = (",", ";", "\t", " ")
DELIMITER_NAMES = {",": "逗号 ,", ";": "分号 ;", "\t": "制表符", " ": "空格", None: "未识别"}
QUOTE_MARKS = {"none": "", "single": "'", "double": '"'}


def _check_columns(df: pd.DataFrame, columns) -> None:
    for c in columns:
        if c not in df.columns:
            raise KeyError(f"字段不存在：{c}")


def detect_delimiter(values):
    """自动识别常见分隔符（逗号/分号/制表符/空格），无法识别时返回 None。"""
    counts = {d: 0 for d in DELIMITERS}
    for value in values:
        if value is None or pd.isna(value):
            continue
        text = str(value)
        for d in DELIMITERS:
            counts[d] += text.count(d)
    best = max(DELIMITERS, key=lambda d: counts[d])
    return best if counts[best] > 0 else None


def _split_value(value, delimiter):
    text = str(value)
    if delimiter is None:
        parts = [text]
    elif delimiter == " ":
        parts = text.split()
    else:
        parts = text.split(delimiter)
    return [p.strip() for p in parts if p.strip()]


def row_to_column(df: pd.DataFrame, key_column, value_column,
                  connector: str = ", ", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按关键字段分组，将值字段的各行用连接符合并为一个单元格。"""
    _check_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同")
    work = df[[key_column, value_column]].dropna(subset=[key_column])
    rows = []
    for key, group in work.groupby(key_column, sort=False):
        items = [f"{prefix}{v}{suffix}" for v in group[value_column].dropna().tolist()]
        rows.append({key_column: key, value_column: connector.join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df: pd.DataFrame, column, delimiter=None, prefix: str = "",
                  suffix: str = "", quote: str = "none") -> pd.DataFrame:
    """列转行：将字段按分隔符拆分为多行。delimiter 为 None 时自动识别。

    quote: "none" 无标记 / "single" 单引号 / "double" 双引号。
    """
    _check_columns(df, [column])
    if quote not in QUOTE_MARKS:
        raise ValueError("文本标记模式无效")
    mark = QUOTE_MARKS[quote]
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    records = []
    for _, row in df.iterrows():
        value = row[column]
        record = row.to_dict()
        if value is None or pd.isna(value):
            records.append(record)
            continue
        items = _split_value(value, delimiter)
        if not items:
            records.append(record)
            continue
        for item in items:
            new_record = dict(record)
            new_record[column] = f"{prefix}{mark}{item}{mark}{suffix}"
            records.append(new_record)
    return pd.DataFrame(records, columns=list(df.columns))
