"""行列转换模块：行转列（聚合）与列转行（逐行拆分）。"""
import pandas as pd

DELIMITER_CANDIDATES = [(",", "逗号"), (";", "分号"), (" ", "空格"), ("\t", "制表符")]
DELIMITER_NAMES = {symbol: name for symbol, name in DELIMITER_CANDIDATES}
TEXT_MARK_MODES = ("none", "single", "double", "csv")
ROW_TO_COLUMN_MODES = ("join", "spread")


def row_to_column(df, key_column, value_column, mode="join",
                  connector=", ", prefix="", suffix=""):
    """行转列。

    join：按聚合关键字分组，将值字段用连接符拼接为一个单元格；
    spread：按聚合关键字分组，将同组的值按出现顺序展开为多列。
    prefix/suffix 会加在每个值的前后。
    """
    for col in (key_column, value_column):
        if col not in df.columns:
            raise ValueError(f"字段不存在：{col}")
    if key_column == value_column:
        raise ValueError("聚合关键字与值字段不能是同一字段")
    if mode not in ROW_TO_COLUMN_MODES:
        raise ValueError(f"不支持的行转列模式：{mode}")

    work = df[[key_column, value_column]].dropna(subset=[key_column]).copy()
    work[value_column] = work[value_column].map(
        lambda v: "" if pd.isna(v) else f"{prefix}{v}{suffix}")
    work = work[work[value_column] != ""]

    if mode == "join":
        if work.empty:
            return pd.DataFrame(columns=[key_column, value_column])
        return work.groupby(key_column, sort=False)[value_column].agg(
            lambda s: connector.join(s.tolist())).reset_index()

    if work.empty:
        return pd.DataFrame(columns=[key_column])
    work["_seq"] = work.groupby(key_column, sort=False).cumcount() + 1
    wide = work.pivot(index=key_column, columns="_seq", values=value_column)
    wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
    wide.columns.name = None
    return wide.reset_index()


def detect_delimiter(series):
    """自动识别字段中最常见的分隔符（逗号/分号/空格/制表符）。"""
    counts = {symbol: 0 for symbol, _ in DELIMITER_CANDIDATES}
    for value in series.dropna().astype(str):
        for symbol in counts:
            if symbol in value:
                counts[symbol] += 1
    best = max(counts, key=lambda s: counts[s])
    if counts[best] == 0:
        raise ValueError("未能自动识别分隔符，请手动指定分隔符")
    return best


def split_value(text, delimiter):
    """按分隔符拆分文本，忽略空白项。"""
    if delimiter == " ":
        parts = text.split()
    else:
        parts = [p.strip() for p in text.split(delimiter)]
    return [p for p in parts if p != ""]


def apply_text_marking(text, mode, delimiter=","):
    """文本标记：none 不加 / single 单引号 / double 双引号 / csv 按 CSV 规则加双引号。"""
    if mode == "none":
        return text
    if mode == "single":
        return "'" + text + "'"
    if mode == "double":
        return '"' + text + '"'
    if mode == "csv":
        if delimiter in text or '"' in text or "\n" in text:
            return '"' + text.replace('"', '""') + '"'
        return text
    raise ValueError(f"不支持的文本标记模式：{mode}")


def column_to_row(df, column, delimiter=None, prefix="", suffix="",
                  text_mark="none", keep_other_columns=True):
    """列转行（逐行模式）：将单元格中的多个值按分隔符拆分为多行。

    delimiter 为 None 时自动识别。返回 (新 DataFrame, 实际使用的分隔符)。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if text_mark not in TEXT_MARK_MODES:
        raise ValueError(f"不支持的文本标记模式：{text_mark}")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
    elif delimiter not in DELIMITER_NAMES:
        raise ValueError("不支持的分隔符")

    columns_out = list(df.columns) if keep_other_columns else [column]
    records = []
    for _, row in df.iterrows():
        cell = row[column]
        if pd.isna(cell):
            items = [None]
        else:
            items = split_value(str(cell), delimiter) or [str(cell).strip()]
        for item in items:
            record = {c: row[c] for c in columns_out}
            if item is None:
                record[column] = None
            else:
                record[column] = apply_text_marking(
                    f"{prefix}{item}{suffix}", text_mark, delimiter)
            records.append(record)
    return pd.DataFrame(records, columns=columns_out), delimiter
