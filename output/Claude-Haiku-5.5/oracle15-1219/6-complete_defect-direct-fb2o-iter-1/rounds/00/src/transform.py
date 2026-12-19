"""数据格式转换模块：行转列（按键聚合）与列转行（逐行拼接）。"""
import pandas as pd

DELIMITERS = {
    "1": (",", "逗号 ,"),
    "2": (";", "分号 ;"),
    "3": ("、", "顿号 、"),
    "4": (" ", "空格"),
    "5": ("\n", "换行符"),
    "6": ("|", "竖线 |"),
}
QUOTE_MODE_KEYS = {"1": "single", "2": "double", "3": "none"}
QUOTE_CHARS = {
    "single": ("'", "'"),
    "double": ('"', '"'),
    "none": ("", ""),
}


def _check_columns(df, columns):
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")


def _text(value):
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value)


def _quote(text, quote_mode):
    if quote_mode not in QUOTE_CHARS:
        raise ValueError(f"不支持的文本标记方式：{quote_mode}")
    left, right = QUOTE_CHARS[quote_mode]
    return f"{left}{text}{right}"


def row_to_column(df, key_column, value_column, label_column=None,
                  delimiter=",", connector="", prefix="", suffix="",
                  quote_mode="none"):
    """
    行转列：按聚合键分组，将每组的值依次拼接为一个单元格。
    每项格式为 prefix + [标签 + connector] + 标记后的值 + suffix，项之间以 delimiter 连接。
    返回每个键一行的 DataFrame，列为 [key_column, value_column]。
    """
    columns = [key_column, value_column]
    if label_column is not None:
        columns.append(label_column)
    _check_columns(df, columns)
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        items = []
        for _, record in group.iterrows():
            body = _quote(_text(record[value_column]), quote_mode)
            if label_column is not None:
                body = f"{_text(record[label_column])}{connector}{body}"
            items.append(f"{prefix}{body}{suffix}")
        rows.append({key_column: key, value_column: delimiter.join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df, columns, delimiter=",", connector="", prefix="", suffix="",
                  quote_mode="none", with_label=True, output_column="转换结果"):
    """
    列转行（逐行模式）：对每一行，将所选字段依次拼接为一个字符串。
    每项格式为 prefix + [字段名 + connector] + 标记后的值 + suffix，项之间以 delimiter 连接。
    返回仅包含结果列的 DataFrame。
    """
    _check_columns(df, columns)
    outputs = []
    for _, record in df.iterrows():
        items = []
        for col in columns:
            body = _quote(_text(record[col]), quote_mode)
            if with_label:
                body = f"{col}{connector}{body}"
            items.append(f"{prefix}{body}{suffix}")
        outputs.append(delimiter.join(items))
    return pd.DataFrame({output_column: outputs})
</parser_error>
