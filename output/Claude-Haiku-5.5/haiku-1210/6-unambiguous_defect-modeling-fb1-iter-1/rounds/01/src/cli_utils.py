"""命令行交互工具：统一输入读取、菜单跳转与输入校验。"""
import math
import os
import re

JUMP_COMMANDS = {"/1": "1", "/2": "2", "/3": "3", "/4": "4", "/5": "5", "/6": "6"}


class SwitchRequest(Exception):
    """用户请求直接切换到其他功能（target 为 "main" 或功能编号）。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class ExitRequest(Exception):
    """用户请求退出程序。"""


def read_input(prompt):
    """读取一行输入，并处理全局命令 /m、/q、/1~/6。"""
    raw = input(prompt).strip()
    lowered = raw.lower()
    if lowered == "/q":
        raise ExitRequest()
    if lowered == "/m":
        raise SwitchRequest("main")
    if lowered in JUMP_COMMANDS:
        raise SwitchRequest(JUMP_COMMANDS[lowered])
    return raw


def print_error(message):
    print(f"[错误] {message}")


def print_info(message):
    print(f"[提示] {message}")


def strip_quotes(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "'"):
        text = text[1:-1]
    return text.strip()


def prompt_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def prompt_float(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print_error("输入值必须为有限数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def prompt_yes_no(prompt, default=None):
    if default is True:
        hint = "[Y/n]"
    elif default is False:
        hint = "[y/N]"
    else:
        hint = "[y/n]"
    while True:
        raw = read_input(f"{prompt} {hint}: ").lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes", "是", "s"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y(是) 或 n(否)。")


def prompt_choice(prompt, options, default=None):
    """options: [(value, label), ...]；可输入序号或取值，返回取值。"""
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        for value, _ in options:
            if raw == value:
                return value
        print_error("无效选项，请重新输入。")


def prompt_select_items(prompt, items, multi=False, allow_empty=False):
    """从列表中选择一项或多项（支持序号或名称，多项用逗号分隔），返回列表。"""
    if not items:
        raise ValueError("没有可供选择的项目。")
    for index, item in enumerate(items, 1):
        print(f"  {index}. {item}")
    while True:
        raw = read_input(prompt)
        if raw == "":
            if allow_empty:
                return []
            print_error("输入不能为空，请重新输入。")
            continue
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        if not multi and len(tokens) > 1:
            print_error("此处只能选择一项，请重新输入。")
            continue
        selected = []
        valid = True
        for token in tokens:
            if token in items:
                item = token
            elif token.isdigit() and 1 <= int(token) <= len(items):
                item = items[int(token) - 1]
            else:
                print_error(f"无效的选择: {token}")
                valid = False
                break
            if item not in selected:
                selected.append(item)
        if valid:
            return selected


def prompt_text(prompt, allow_empty=False, default=None):
    while True:
        raw = read_input(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print_error("输入不能为空，请重新输入。")
            continue
        return raw


def prompt_path(prompt, extensions=None, must_exist=True):
    while True:
        raw = strip_quotes(read_input(prompt))
        if not raw:
            print_error("路径不能为空，请重新输入。")
            continue
        if must_exist and not os.path.isfile(raw):
            print_error("文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print_error(f"文件格式不正确，仅支持: {', '.join(extensions)}")
            continue
        return raw
