"""通用工具：命令行输入校验、表格打印、工作表名与文件名处理。"""

import math
import re

EXCEL_SHEET_MAX_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\[\]]')


def prompt_text(message, allow_empty=False):
    """读取非空文本；allow_empty=True 时允许直接回车返回空字符串。"""
    while True:
        value = input(message).strip()
        if value or allow_empty:
            return value
        print("输入不能为空，请重新输入。")


def prompt_int(message, default=None, min_value=None, max_value=None):
    """读取整数，并校验范围。直接回车时返回 default（若提供）。"""
    while True:
        raw = input(message).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效，请输入不大于 {max_value} 的整数。")
            continue
        return value


def prompt_float(message, positive=False):
    """读取有限浮点数；positive=True 时要求大于 0。"""
    while True:
        raw = input(message).strip()
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入无效，请输入有限的数值。")
            continue
        if positive and value <= 0:
            print("输入无效，数值必须大于 0。")
            continue
        return value


def prompt_choice(title, options, message="请选择编号: "):
    """显示选项列表，返回所选选项的值。options 为 (值, 显示文本) 列表。"""
    print(title)
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    while True:
        raw = input(message).strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        for value, _ in options:
            if raw == str(value):
                return value
        print("输入无效，请输入列表中的编号。")


def prompt_yes_no(message, default=True):
    """读取是/否回答。"""
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{message} {suffix}: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def prompt_column(columns, message="请选择字段（输入编号或字段名）: "):
    """从字段列表中选择一个字段，支持编号或字段名输入。"""
    columns = list(columns)
    if not columns:
        raise ValueError("没有可供选择的字段。")
    print("可选字段：")
    for index, column in enumerate(columns, 1):
        print(f"  {index}. {column}")
    while True:
        raw = input(message).strip()
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        for column in columns:
            if str(column) == raw:
                return column
        print("字段无效，请输入列表中的编号或字段名。")


def check_sheet_name(name):
    """检查名称是否符合 Excel 工作表命名规则，返回 (是否合法, 原因)。"""
    if not name:
        return False, "工作表名称不能为空"
    if len(name) > EXCEL_SHEET_MAX_LENGTH:
        return False, f"工作表名称不能超过 {EXCEL_SHEET_MAX_LENGTH} 个字符"
    if _INVALID_SHEET_CHARS.search(name):
        return False, "工作表名称不能包含 : \\ / ? * [ ] 字符"
    if name.startswith("'") or name.endswith("'"):
        return False, "工作表名称不能以单引号开头或结尾"
    return True, ""


def sanitize_sheet_name(name, used_names=()):
    """将任意文本转换为合法且不重复的工作表名称。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:EXCEL_SHEET_MAX_LENGTH]
    used_lower = {str(item).lower() for item in used_names}
    candidate = text
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = text[: EXCEL_SHEET_MAX_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def safe_filename(name):
    """将文本转换为可用作文件名的字符串。"""
    cleaned = _INVALID_FILE_CHARS.sub("_", str(name)).strip()
    return cleaned or "unnamed"


def print_dataframe(df, max_rows=None):
    """以文本表格形式打印 DataFrame，可限制显示行数。"""
    if df is None:
        print("（无数据）")
        return
    if max_rows is not None and len(df) > max_rows:
        print(df.head(max_rows).to_string(index=False))
        print(f"...（仅显示前 {max_rows} 行，共 {len(df)} 行）")
    else:
        print(df.to_string(index=False))
