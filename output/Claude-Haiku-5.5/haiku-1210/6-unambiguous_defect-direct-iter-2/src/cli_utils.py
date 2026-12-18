"""交互式输入工具：带校验的输入函数，所有提示信息均为中文。"""

import os
import re


class ReturnToMain(Exception):
    """用户输入 m，要求返回主菜单。"""


class JumpTo(Exception):
    """用户输入 >编号，要求直接跳转到主菜单中的某个功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = str(target)


NAV_HINT = "提示：输入 m 返回主菜单，输入 >编号 直接跳转到主菜单功能（如 >3）。"

_JUMP_PATTERN = re.compile(r">\s*(\d+)")


def ask(prompt=""):
    """读取一行输入并去除首尾空白；处理全局导航指令。"""
    text = input(prompt).strip()
    if text.lower() == "m":
        raise ReturnToMain()
    match = _JUMP_PATTERN.fullmatch(text)
    if match:
        raise JumpTo(match.group(1))
    return text


def print_error(message):
    print(f"错误：{message}")


def print_info(message):
    print(message)


def ask_nonempty(prompt):
    while True:
        text = ask(prompt)
        if text:
            return text
        print_error("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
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


def ask_float(prompt, default=None, min_value=None, max_value=None):
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = float(text)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if value != value or value in (float("inf"), float("-inf")):
            print_error("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_choice(prompt, options, default=None):
    """options: [(键, 说明), ...]；返回所选键（字符串）。"""
    for key, label in options:
        print(f"  {key}. {label}")
    keys = [key for key, _ in options]
    while True:
        text = ask(prompt).lower()
        if text == "" and default is not None:
            return default
        if text in keys:
            return text
        print_error(f"无效选项，请输入 {' / '.join(keys)} 中的一个。")


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        text = ask(f"{prompt} {hint}: ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def ask_columns(columns, prompt, allow_empty=False, max_count=None):
    """选择字段：支持字段名或从1开始的编号，多个用逗号分隔。返回字段名列表。"""
    names = [str(name) for name in columns]
    if not names:
        print_error("当前数据没有可选字段。")
        return []
    print_info("可选字段：")
    for index, name in enumerate(names, 1):
        print_info(f"  {index}. {name}")
    while True:
        text = ask(prompt)
        if not text:
            if allow_empty:
                return []
            print_error("请至少选择一个字段。")
            continue
        tokens = [token.strip() for token in re.split(r"[,，]", text) if token.strip()]
        chosen = []
        error = None
        for token in tokens:
            if token in names:
                column = token
            elif token.isdigit() and 1 <= int(token) <= len(names):
                column = names[int(token) - 1]
            else:
                error = f"字段不存在：{token}"
                break
            if column not in chosen:
                chosen.append(column)
        if error:
            print_error(error)
            continue
        if max_count is not None and len(chosen) > max_count:
            print_error(f"最多只能选择 {max_count} 个字段。")
            continue
        return chosen


def ask_column(columns, prompt):
    return ask_columns(columns, prompt, max_count=1)[0]


def ask_file_path(prompt, extensions=None):
    while True:
        text = ask_nonempty(prompt).strip('"').strip("'")
        if not os.path.isfile(text):
            print_error("文件不存在，请重新输入。")
            continue
        if extensions and not text.lower().endswith(tuple(extensions)):
            print_error(f"文件扩展名必须为：{', '.join(extensions)}")
            continue
        return text


def ask_save_path(prompt, extensions, default=None):
    while True:
        text = ask(prompt).strip('"').strip("'")
        if not text:
            if default is None:
                print_error("路径不能为空。")
                continue
            text = default
        if not text.lower().endswith(tuple(extensions)):
            print_error(f"文件扩展名必须为：{', '.join(extensions)}")
            continue
        directory = os.path.dirname(os.path.abspath(text))
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError as exc:
            print_error(f"无法创建目录：{exc}")
            continue
        return text
