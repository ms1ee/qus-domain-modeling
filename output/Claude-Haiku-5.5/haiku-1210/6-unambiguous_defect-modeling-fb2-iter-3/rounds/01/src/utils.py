"""共享工具：导航指令与带校验的用户输入函数。"""
import math
import os
import re

import pandas as pd
from pandas.api import types as ptypes


class BackToMain(Exception):
    """用户输入 b，返回主菜单。"""


class SwitchFunction(Exception):
    """用户输入 #编号，直接切换到其他功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


_SWITCH_PATTERN = re.compile(r"^#(\d+)$")
_SPLIT_PATTERN = re.compile(r"[,，\s]+")


def read_input(prompt):
    """读取一行输入，并处理全局导航指令。"""
    raw = input(prompt).strip()
    if raw.lower() == "b":
        raise BackToMain()
    match = _SWITCH_PATTERN.match(raw)
    if match:
        raise SwitchFunction(int(match.group(1)))
    return raw


def print_error(message):
    print(f"输入错误：{message}")


def ask_int(prompt, default=None, min_value=None, max_value=None):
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
            print_error(f"数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None, max_value=None):
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print_error("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"数值不能大于 {max_value}。")
            continue
        return value


def ask_text(prompt, default=None, allow_empty=False):
    while True:
        raw = read_input(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print_error("输入不能为空。")
            continue
        return raw


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y(是) 或 n(否)。")


def ask_choice(prompt, options):
    """显示编号选项，接受编号或选项文本，返回选项文本。"""
    if not options:
        raise ValueError("没有可选项。")
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        raw = read_input(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        if raw in options:
            return raw
        print_error("请从列表中选择有效的编号或名称。")


def ask_multi_choice(prompt, options):
    """多选：支持编号/名称，逗号分隔；输入 all 或 全部 选择全部。"""
    if not options:
        raise ValueError("没有可选项。")
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        raw = read_input(prompt)
        if raw.lower() in ("all", "全部"):
            return list(options)
        tokens = [t for t in _SPLIT_PATTERN.split(raw) if t]
        if not tokens:
            print_error("请至少选择一个选项。")
            continue
        chosen = []
        valid = True
        for token in tokens:
            if token in options:
                item = token
            elif token.isdigit() and 1 <= int(token) <= len(options):
                item = options[int(token) - 1]
            else:
                print_error(f"无效选项：{token}")
                valid = False
                break
            if item not in chosen:
                chosen.append(item)
        if valid:
            return chosen


def ask_path(prompt, must_exist=True, suffixes=None):
    while True:
        raw = read_input(prompt).strip('"').strip("'")
        if raw == "":
            print_error("路径不能为空。")
            continue
        path = os.path.expanduser(raw)
        if must_exist and not os.path.isfile(path):
            print_error("文件不存在，请重新输入。")
            continue
        if suffixes and os.path.splitext(path)[1].lower() not in suffixes:
            print_error(f"文件格式不支持，仅支持：{', '.join(suffixes)}")
            continue
        return os.path.abspath(path)


def candidate_columns(df, numeric_only=False):
    columns = list(df.columns)
    if numeric_only:
        columns = [c for c in columns
                   if ptypes.is_numeric_dtype(df[c]) and not ptypes.is_bool_dtype(df[c])]
    return columns


def _resolve_column(token, columns):
    for column in columns:
        if str(column) == token:
            return column
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(columns):
            return columns[index - 1]
    return None


def ask_columns(prompt, df, numeric_only=False, min_count=1, max_count=None):
    """选择字段（编号或名称，逗号分隔）。没有可用字段时返回 None。"""
    columns = candidate_columns(df, numeric_only)
    if not columns:
        print_error("当前数据中没有符合条件的字段。")
        return None
    print("可选字段：")
    for i, column in enumerate(columns, 1):
        print(f"  {i}. {column}")
    while True:
        raw = read_input(prompt)
        tokens = [t for t in _SPLIT_PATTERN.split(raw) if t]
        if not tokens:
            print_error("请输入至少一个字段。")
            continue
        selected = []
        valid = True
        for token in tokens:
            column = _resolve_column(token, columns)
            if column is None:
                print_error(f"字段 '{token}' 不存在。")
                valid = False
                break
            if column not in selected:
                selected.append(column)
        if not valid:
            continue
        if len(selected) < min_count:
            print_error(f"至少需要选择 {min_count} 个字段。")
            continue
        if max_count is not None and len(selected) > max_count:
            print_error(f"最多只能选择 {max_count} 个字段。")
            continue
        return selected


def ask_column(prompt, df, numeric_only=False):
    """选择单个字段，没有可用字段时返回 None。"""
    result = ask_columns(prompt, df, numeric_only=numeric_only, min_count=1, max_count=1)
    return None if result is None else result[0]
