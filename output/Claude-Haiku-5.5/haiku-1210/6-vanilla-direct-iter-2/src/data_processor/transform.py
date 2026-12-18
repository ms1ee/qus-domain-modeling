"""行列转换模块：行转列（聚合）与列转行（逐行拆分）。"""

import pandas as pd

QUOTE_MARKS = {"none": "", "single": "'", "double": '"'}
DELIMITER_CANDIDATES = (",", ";", " ", "\t")
DELIMITER_NAMES = {",": "逗号", ";": "分号", " ": "空格", "\t": "制表符"}


def detect_delimiter(series, sample_size=500):
    """自动识别常见分隔符（逗号、分号、空格、Tab）。

    优先选择出现在最多行中的分隔符，其次比较出现总次数。
    无法识别时返回 None。
    """
    sample = [str(v) for v in series.dropna().head(sample_size)]
    if not sample:
        return None
    best = None
    best_score = (0, 0)
    for delim in DELIMITER_CANDIDATES:
        rows = sum(1 for text in sample if delim in text)
        total = sum(text.count(delim) for text in sample)
        if (rows, total) > best_score:
            best, best_score = delim, (rows, total)
    return best


def _check_columns(df, columns):
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")


def _strip_mark(item, mark):
    if mark and len(item) >= 2 and item[0] == mark and item[-1] == mark:
        return item[1:-1]
    return item


def split_column_to_rows(df, column, delimiter=None, quote="none",
                         prefix="", suffix="", connector=""):
    """列转行：将某字段按分隔符拆分为多行。

    每个拆分项按 prefix + 标记 + 项 + 标记 + suffix 格式化；
    同一原记录的拆分项之间（非末尾项）追加 connector。
    delimiter 为 None 时自动识别分隔符。
    """
    _check_columns(df, [column])
    if quote not in QUOTE_MARKS:
        raise ValueError("文本标记方式仅支持 none、single、double。")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
        if delimiter is None:
            raise ValueError("无法自动识别分隔符，请手动指定分隔符。")
    mark = QUOTE_MARKS[quote]

    records = []
    for _, row in df.iterrows():
        value = row[column]
        if pd.isna(value):
            items = []
        else:
            items = [p.strip() for p in str(value).split(delimiter)]
            items = [_strip_mark(p, mark) for p in items if p.strip() != ""]
        for index, item in enumerate(items):
            record = row.to_dict()
            text = f"{prefix}{mark}{item}{mark}{suffix}"
            if connector and index < len(items) - 1:
                text += connector
            record[column] = text
            records.append(record)
    return pd.DataFrame(records, columns=list(df.columns))


def row_to_column(df, key_columns, value_column, connector=",",
                  prefix="", suffix="", pivot_column=None):
    """行转列：按关键字段聚合值字段。

    - 未指定 pivot_column：每个关键字段组合输出一行，值字段按 connector 连接。
    - 指定 pivot_column：以该字段的取值展开为列，单元格内为连接后的值。
    每个值在连接前加上 prefix、追加 suffix。
    """
    if not key_columns:
        raise ValueError("请至少指定一个聚合关键字段。")
    _check_columns(df, list(key_columns) + [value_column])
    if value_column in key_columns:
        raise ValueError("值字段不能同时作为聚合关键字段。")
    if pivot_column is not None:
        _check_columns(df, [pivot_column])
        if pivot_column in key_columns or pivot_column == value_column:
            raise ValueError("展开字段不能与关键字段或值字段重复。")

    def join_values(series):
        return connector.join(f"{prefix}{v}{suffix}" for v in series.dropna().astype(str))

    if pivot_column is None:
        result = (
            df.groupby(list(key_columns), dropna=False, sort=False)[value_column]
            .apply(join_values)
            .reset_index()
        )
        return result

    grouped = df.groupby(list(key_columns) + [pivot_column], dropna=False, sort=False)[value_column]
    wide = grouped.apply(join_values).unstack(pivot_column).reset_index()
    wide.columns = [str(c) for c in wide.columns]
    return wide
