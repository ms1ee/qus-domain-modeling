"""命令行输入校验工具。所有错误提示均为中文。"""

import math
import os
import re


class InputError(ValueError):
    """用户输入不合法时抛出的异常。"""


SELECTION_SEPARATOR = re.compile(r"[,，、;；]")
MAPPING_SEPARATOR = re.compile(r"[,，;；]")


def ask_text(prompt, default=None, allow_empty=False):
    """读取非空文本。"""
    while True:
        raw = input(prompt).strip()
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    """读取整数并检查范围。"""
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_float(prompt, min_value=None, max_value=None, default=None):
    """读取有限浮点数并检查范围。"""
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    """读取是/否回答。"""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{prompt} {hint}: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是", "1"):
            return True
        if raw in ("n", "no", "否", "0"):
            return False
        print("请输入 y（是）或 n（否）。")


def ask_choice(prompt, options, default=None):
    """从给定的选项编号集合中读取一个值。"""
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        if raw in options:
            return raw
        print(f"无效选项，请输入以下之一：{', '.join(options)}")


def parse_selection(text, options, allow_multiple=False):
    """解析用户对选项的选择（编号或名称，多个用逗号分隔）。"""
    tokens = [token.strip() for token in SELECTION_SEPARATOR.split(text) if token.strip()]
    if not tokens:
        raise InputError("输入不能为空，请重新输入。")
    if len(tokens) > 1 and not allow_multiple:
        raise InputError("此处只能选择一项，请重新输入。")
    selected = []
    for token in tokens:
        if token in options:
            item = token
        elif token.isdigit() and 1 <= int(token) <= len(options):
            item = options[int(token) - 1]
        else:
            raise InputError(f"无效的选项：{token}，请输入编号或名称。")
        if item not in selected:
            selected.append(item)
    return selected


def ask_selection(prompt, options, allow_multiple=False):
    """展示编号列表并读取用户选择，返回选中项列表。"""
    if not options:
        raise InputError("没有可供选择的选项。")
    for index, option in enumerate(options, 1):
        print(f"  {index}. {option}")
    while True:
        raw = input(prompt).strip()
        try:
            return parse_selection(raw, options, allow_multiple)
        except InputError as exc:
            print(exc)


def ask_existing_file(prompt, extensions=None):
    """读取已存在的文件路径，并检查扩展名。"""
    lowered = tuple(ext.lower() for ext in extensions) if extensions else None
    while True:
        raw = input(prompt).strip().strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if not os.path.isfile(raw):
            print("文件不存在，请重新输入。")
            continue
        if lowered and os.path.splitext(raw)[1].lower() not in lowered:
            print(f"文件格式不支持，仅支持：{', '.join(lowered)}")
            continue
        return raw


def ask_output_path(prompt, default):
    """读取输出路径，留空则使用默认路径。"""
    raw = input(prompt).strip().strip('"').strip("'")
    return raw if raw else default


def parse_mapping(text):
    """解析 原值=新值 形式的映射规则，返回字典。"""
    pairs = [pair.strip() for pair in MAPPING_SEPARATOR.split(text) if pair.strip()]
    if not pairs:
        raise InputError("映射规则不能为空，格式为：原值=新值")
    mapping = {}
    for pair in pairs:
        if "=" not in pair:
            raise InputError(f"映射格式错误：“{pair}”，应为 原值=新值")
        key, value = pair.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise InputError(f"映射格式错误：“{pair}”，原值不能为空。")
        mapping[key] = value
    return mapping


def ask_mapping(prompt):
    """读取枚举映射规则。"""
    while True:
        raw = input(prompt).strip()
        try:
            return parse_mapping(raw)
        except InputError as exc:
            print(exc)
