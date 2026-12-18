"""行列转换模块：行转列（透视）、列转行（按分隔符拆分为多行）、
逐行合并为文本（可配置分隔符、连接符、前后缀与引号模式）。"""
import numbers

import pandas as pd

DELIMITER_OPTIONS = [(",", "逗号"), (";", "分号"), ("\t", "制表符"), (" ", "空格")]
DELIMITER_CANDIDATES = [",", ";", "\t", " ", "，", "；"]
_DELIMITER_NAMES = {
    ",": "逗号",
    ";": "分号",
    "\t": "制表符",
    " ": "空格",
    "，": "中文逗号",
    "；": "中文分号",
}
QUOTE_MODE_OPTIONS = [
    ("none", "不加引号"),
    ("double_all", "所有值加双引号"),
    ("double_text", "仅文本值加双引号（数字不加）"),
    ("single_all", "所有值加单引号"),
]
_QUOTE_MODES = {key for key, _ in QUOTE_MODE_OPTIONS}


def describe_delimiter(delimiter):
    if not delimiter:
        return "未识别到分隔符（不拆分）"
    return _DELIMITER_NAMES.get(delimiter, repr(delimiter))


def detect_delimiter(texts):
    """从文本集合中自动识别最常见的分隔符，无法识别时返回 None。"""
    counts = {candidate: 0 for candidate in DELIMITER_CANDIDATES}
    for text in texts:
        for candidate in DELIMITER_CANDIDATES:
            counts[candidate] += text.count(candidate)
    best, best_count = None, 0
    for candidate in DELIMITER_CANDIDATES:
        if counts[candidate] > best_count:
            best, best_count = candidate, counts[candidate]
    return best


def detect_delimiter_for_series(series):
    texts = [str(v) for v in series.dropna()]
    return detect_delimiter(texts)


def row_to_column(df, key_column, value_column, connector="_", prefix="", suffix=""):
    """行转列：按聚合键分组，同一键的多行值依次展开为多列。

    新列名格式为 「前缀 + 值字段名 + 连接符 + 序号 + 后缀」。
    """
    for column in (key_column, value_column):
        if column not in df.columns:
            raise ValueError(f"字段不存在：{column}")
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    work = df[[key_column, value_column]].dropna(subset=[key_column]).copy()
    if work.empty:
        raise ValueError("没有有效的聚合键数据。")
    work["_序号"] = work.groupby(key_column).cumcount() + 1
    wide = work.pivot(index=key_column, columns="_序号", values=value_column)
    wide.columns = [
        f"{prefix}{value_column}{connector}{int(i)}{suffix}" for i in wide.columns
    ]
    return wide.reset_index()


def _split_cell(value, delimiter):
    if pd.isna(value):
        return [value]
    parts = [p.strip() for p in str(value).split(delimiter)]
    parts = [p for p in parts if p]
    return parts if parts else [None]


def column_to_row(df, column, delimiter=None):
    """列转行：将字段中按分隔符连接的多个值拆分为多行（其他字段复制到每一行）。

    delimiter 为 None 时自动识别分隔符。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if delimiter is None:
        delimiter = detect_delimiter_for_series(df[column])
    if not delimiter:
        return df.copy()
    result = df.copy()
    result[column] = df[column].map(lambda v: _split_cell(v, delimiter))
    return result.explode(column, ignore_index=True)


def quote_value(value, quote_mode):
    """按引号模式处理单个值：none / double_all / double_text / single_all。"""
    if pd.isna(value):
        return ""
    text = str(value)
    if quote_mode == "none":
        return text
    if quote_mode == "single_all":
        return "'" + text.replace("'", "''") + "'"
    if quote_mode == "double_text" and isinstance(value, numbers.Number) and not isinstance(value, bool):
        return text
    return '"' + text.replace('"', '""') + '"'


def row_join(df, columns, delimiter=",", connector="", prefix="", suffix="",
             quote_mode="none", output_column="合并结果"):
    """逐行模式：将每一行所选字段合并为一个文本字段。

    每个值依次加上 前缀/后缀 与引号，项与项之间使用 「分隔符 + 连接符」连接。
    返回追加了输出字段的新 DataFrame。
    """
    if quote_mode not in _QUOTE_MODES:
        raise ValueError(f"不支持的引号模式：{quote_mode}")
    if not columns:
        raise ValueError("请至少选择一个用于合并的字段。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    for column in columns:
        if column not in df.columns:
            raise ValueError(f"字段不存在：{column}")
    separator = delimiter + connector
    result = df.copy()
    if df.empty:
        result[output_column] = pd.Series(dtype=object)
        return result

    def join_row(row):
        items = [f"{prefix}{quote_value(v, quote_mode)}{suffix}" for v in row]
        return separator.join(items)

    result[output_column] = df[columns].apply(join_row, axis=1)
    return result
