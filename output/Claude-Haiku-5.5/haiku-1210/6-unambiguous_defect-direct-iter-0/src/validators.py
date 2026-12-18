"""命令行输入校验模块。

所有用户输入均经过本模块校验，错误提示均为中文。
用户可在任意输入位置输入 "#编号" 直接跳转到对应功能模块（#0 返回主菜单）。
"""

import math
import os
import re

JUMP_PREFIX = "#"
JUMP_TARGETS = ("0", "1", "2", "3", "4", "5", "6")
YES_WORDS = ("y", "yes", "是", "s")
NO_WORDS = ("n", "no", "否")


class NavigateSignal(Exception):
    """用户输入 #编号 时抛出，用于直接切换功能模块（0 表示返回主菜单）。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def read_input(prompt_text):
    """读取一行输入并去除首尾空白；若为跳转指令则抛出 NavigateSignal。"""
    raw = input(prompt_text).strip()
    if raw.startswith(JUMP_PREFIX) and raw[len(JUMP_PREFIX):] in JUMP_TARGETS:
        raise NavigateSignal(raw[len(JUMP_PREFIX):])
    return raw


def ask_int(prompt_text, default=None, min_value=None, max_value=None):
    """询问整数输入，并校验范围。"""
    while True:
        raw = read_input(prompt_text)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt_text, default=None, min_value=None):
    """询问浮点数输入，并校验最小值。"""
    while True:
        raw = read_input(prompt_text)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print("输入错误：数字必须是有限值。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：数值不能小于 {min_value}。")
            continue
        return value


def ask_str(prompt_text, default=None, allow_empty=False):
    """询问字符串输入。"""
    while True:
        raw = read_input(prompt_text)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入错误：该项不能为空。")
            continue
        return raw


def ask_yes_no(prompt_text, default=None):
    """询问是/否，返回布尔值。"""
    if default is None:
        suffix = "(y/n)"
    else:
        suffix = "(Y/n)" if default else "(y/N)"
    while True:
        raw = read_input(f"{prompt_text} {suffix}: ").lower()
        if raw == "" and default is not None:
            return default
        if raw in YES_WORDS:
            return True
        if raw in NO_WORDS:
            return False
        print("输入错误：请输入 y 或 n。")


def ask_file(prompt_text):
    """询问已存在的文件路径，返回绝对路径。"""
    while True:
        raw = read_input(prompt_text).strip('"').strip("'")
        if not raw:
            print("输入错误：文件路径不能为空。")
            continue
        if not os.path.isfile(raw):
            print("输入错误：文件不存在，请重新输入。")
            continue
        return os.path.abspath(raw)


def ask_output_file(prompt_text, extensions):
    """询问输出文件路径，并校验扩展名。"""
    while True:
        raw = read_input(prompt_text).strip('"').strip("'")
        if not raw:
            print("输入错误：输出路径不能为空。")
            continue
        ext = os.path.splitext(raw)[1].lower()
        if ext not in extensions:
            print(f"输入错误：文件扩展名必须为 {'/'.join(extensions)} 之一。")
            continue
        return os.path.abspath(raw)


def ask_single(prompt_text, options):
    """展示选项并询问单选，返回选项的 0 基索引。"""
    if not options:
        raise ValueError("选项列表为空")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    return ask_int(prompt_text, min_value=1, max_value=len(options)) - 1


def ask_multi(prompt_text, options, min_count=1):
    """展示选项并询问多选（逗号或空格分隔），返回去重后的 0 基索引列表。"""
    if not options:
        raise ValueError("选项列表为空")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    while True:
        raw = read_input(prompt_text)
        parts = [p for p in re.split(r"[,，\s]+", raw) if p]
        if not parts:
            print("输入错误：请输入至少一个编号。")
            continue
        try:
            indexes = [int(p) - 1 for p in parts]
        except ValueError:
            print("输入错误：请输入编号（多个编号用逗号分隔）。")
            continue
        if any(i < 0 or i >= len(options) for i in indexes):
            print("输入错误：存在超出范围的编号。")
            continue
        unique = []
        for i in indexes:
            if i not in unique:
                unique.append(i)
        if len(unique) < min_count:
            print(f"输入错误：至少需要选择 {min_count} 项。")
            continue
        return unique
