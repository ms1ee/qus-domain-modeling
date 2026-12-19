"""命令行输入校验工具（所有错误提示均为中文）。"""
import math
import os
import re

GLOBAL_COMMANDS = {"m": "main", "h": "history", "q": "quit"}


class NavigateSignal(Exception):
    """用于在任意菜单中直接跳转：返回主菜单、查看历史、退出或切换到指定模块。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def read_command(prompt):
    """读取菜单类输入，支持快捷指令：m 主菜单、h 历史记录、q 退出、@编号 切换模块。"""
    raw = input(prompt).strip()
    lowered = raw.lower()
    if lowered in GLOBAL_COMMANDS:
        raise NavigateSignal(GLOBAL_COMMANDS[lowered])
    if raw.startswith("@") and raw[1:].isdigit():
        raise NavigateSignal(f"module:{raw[1:]}")
    return raw


def prompt_index(prompt, max_index, allow_zero=True):
    """读取菜单编号，返回整数。"""
    low = 0 if allow_zero else 1
    while True:
        raw = read_command(prompt)
        if raw.isdigit() and low <= int(raw) <= max_index:
            return int(raw)
        print(f"输入无效，请输入 {low} 到 {max_index} 之间的整数编号。")


def prompt_int(prompt, default=None, min_value=None, max_value=None):
    """读取整数，支持默认值与范围校验。"""
    while True:
        raw = read_command(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效，数值不能大于 {max_value}。")
            continue
        return value


def prompt_float(prompt, default=None, min_value=None):
    """读取浮点数，支持默认值与最小值校验。"""
    while True:
        raw = read_command(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入无效，请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效，数值不能小于 {min_value}。")
            continue
        return value


def prompt_yes_no(prompt, default=None):
    """读取是/否回答（支持 y/n、是/否）。"""
    truthy = {"y", "yes", "是"}
    falsy = {"n", "no", "否"}
    while True:
        raw = read_command(prompt).lower()
        if raw == "" and default is not None:
            return default
        if raw in truthy:
            return True
        if raw in falsy:
            return False
        print("输入无效，请输入 y（是）或 n（否）。")


def prompt_text(prompt, default=None, allow_empty=True, keep_spaces=False):
    """读取自由文本（不做导航指令解析，避免文本内容被误识别）。"""
    while True:
        raw = input(prompt)
        if not keep_spaces:
            raw = raw.strip()
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def prompt_path(prompt, extensions=(".xlsx", ".xls")):
    """读取并校验文件路径，返回绝对路径。"""
    while True:
        raw = prompt_text(prompt, allow_empty=False).strip('"').strip("'")
        if not os.path.isfile(raw):
            print("文件不存在，请检查路径后重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"文件格式不支持，仅支持：{'、'.join(extensions)}")
            continue
        return os.path.abspath(raw)


def parse_column_selection(raw, columns, multiple=False):
    """解析字段选择输入（支持编号或字段名，多个用逗号分隔）。"""
    cols = list(columns)
    lookup = {str(c): c for c in cols}
    tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
    if not tokens:
        raise ValueError("请输入至少一个字段。")
    if not multiple and len(tokens) > 1:
        raise ValueError("本步骤只能选择一个字段。")
    result = []
    for token in tokens:
        if token in lookup:
            name = lookup[token]
        elif token.isdigit() and 1 <= int(token) <= len(cols):
            name = cols[int(token) - 1]
        else:
            raise ValueError(f"字段不存在：{token}")
        if name not in result:
            result.append(name)
    return result if multiple else result[0]


def prompt_column(prompt, columns, multiple=False):
    """读取字段选择，返回字段名（单选）或字段名列表（多选）。"""
    while True:
        raw = prompt_text(prompt, allow_empty=False)
        try:
            return parse_column_selection(raw, columns, multiple)
        except ValueError as exc:
            print(f"输入无效：{exc}")
