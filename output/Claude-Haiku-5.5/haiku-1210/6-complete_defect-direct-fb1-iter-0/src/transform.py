"""行列转换模块：行转列（聚合）与列转行（逐行模式）。"""

import pandas as pd

RESULT_COLUMN = "合并结果"
ROW_RESULT_COLUMN = "行转换结果"

DELIMITER_OPTIONS = [
    ("逗号 ,", ","),
    ("分号 ;", ";"),
    ("空格", " "),
    ("制表符", "\t"),
    ("换行符", "\n"),
    ("竖线 |", "|"),
]

MARK_OPTIONS = [
    ("不加文本标记", "none"),
    ("单引号 '", "single"),
    ("双引号 \"", "double"),
]

MARK_CHARS = {"none": "", "single": "'", "double": '"'}


def _validate_columns(df, columns):
    for col in columns:
        if col not in df.columns:
            raise ValueError(f"字段不存在：{col}")


def row_to_column(df, key_column, value_column, delimiter=",", connector="", prefix="", suffix=""):
    """行转列：按关键字段分组，将值字段的各项合并为一个字符串。

    每项格式为 prefix + connector + 值 + suffix，各项之间以 delimiter 分隔。
    返回 DataFrame，列为 [关键字段, 合并结果]。
    """
    _validate_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    subset = df[[key_column, value_column]].dropna(subset=[key_column])
    rows = []
    for key, group in subset.groupby(key_column, sort=False):
        items = [
            f"{prefix}{connector}{value}{suffix}"
            for value in group[value_column].dropna()
        ]
        rows.append({key_column: key, RESULT_COLUMN: delimiter.join(items)})
    return pd.DataFrame(rows, columns=[key_column, RESULT_COLUMN])


def column_to_row(df, columns, delimiter=",", mark="none", prefix="", suffix="",
                  connector="", include_field_names=False):
    """列转行（逐行模式）：每一行数据的所选字段合并为一条文本记录。

    - mark 为文本标记方式：'none' / 'single'（单引号）/ 'double'（双引号）
    - 每项格式为 prefix + [字段名 + connector | connector] + 标记值 + suffix
    返回 DataFrame，单列 [行转换结果]。
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    _validate_columns(df, columns)
    if mark not in MARK_CHARS:
        raise ValueError("文本标记方式只能为 'none'、'single' 或 'double'。")
    quote = MARK_CHARS[mark]
    lines = []
    for _, row in df[list(columns)].iterrows():
        items = []
        for col in columns:
            value = row[col]
            text = "" if pd.isna(value) else str(value)
            body = f"{quote}{text}{quote}"
            if include_field_names:
                body = f"{col}{connector}{body}"
            else:
                body = f"{connector}{body}"
            items.append(f"{prefix}{body}{suffix}")
        lines.append(delimiter.join(items))
    return pd.DataFrame({ROW_RESULT_COLUMN: lines}, columns=[ROW_RESULT_COLUMN])
