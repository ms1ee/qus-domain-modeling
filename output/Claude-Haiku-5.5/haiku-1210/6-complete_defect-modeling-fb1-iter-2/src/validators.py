"""命令行输入校验工具函数。所有提示与错误信息均为中文。"""
import os
import re

CANCEL_TOKEN = "!"


class InputCancelled(Exception):
    """用户输入 ! 以取消当前操作。"""


def read_input(prompt):
    """读取一行输入并去除首尾空白；输入 ! 时抛出 InputCancelled。"""
    text = input(f"{prompt}：").strip()
    if text == CANCEL_TOKEN:
        raise InputCancelled()
    return text


def ask_text(prompt, allow_empty=False):
    """询问文本内容。"""
    while True:
        text = read_input(prompt)
        if text or allow_empty:
            return text
        print("输入无效：内容不能为空。")


def _validate_int(text, minimum, maximum):
    """校验整数输入，返回 (值, 错误信息)。"""
    try:
        value = int(text)
    except ValueError:
        return None, "输入无效：请输入整数。"
    if minimum is not None and value < minimum:
        return None, f"输入无效：数值不能小于 {minimum}。"
    if maximum is not None and value > maximum:
        return None, f"输入无效：数值不能大于 {maximum}。"
    return value, None


def ask_int(prompt, minimum=None, maximum=None, default=None):
    """询问整数，可指定范围与默认值。"""
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        text = read_input(f"{prompt}{hint}")
        if text == "" and default is not None:
            return default
        value, error = _validate_int(text, minimum, maximum)
        if error:
            print(error)
            continue
        return value


def ask_optional_int(prompt, minimum=None, maximum=None):
    """询问可选整数，直接回车返回 None。"""
    while True:
        text = read_input(f"{prompt}（直接回车跳过）")
        if text == "":
            return None
        value, error = _validate_int(text, minimum, maximum)
        if error:
            print(error)
            continue
        return value


def ask_yes_no(prompt, default=False):
    """询问是/否。"""
    hint = "Y/n" if default else "y/N"
    while True:
        text = read_input(f"{prompt}（{hint}）").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_option(prompt, options, show=True):
    """从 {编号: 说明} 字典中选择一个编号，返回编号字符串。"""
    if show:
        for key, label in options.items():
            print(f"  {key}. {label}")
    while True:
        text = read_input(prompt)
        if text in options:
            return text
        print("输入无效：请输入列表中存在的编号。")


def ask_selection(prompt, options, multiple=False, allow_all=False):
    """从字符串选项列表中选择（支持编号或名称），返回选中项列表。"""
    options = [str(option) for option in options]
    if not options:
        raise ValueError("没有可供选择的选项")
    for index, option in enumerate(options, start=1):
        print(f"  {index}. {option}")
    tips = ["可输入编号或名称"]
    if multiple:
        tips.append("多个用逗号分隔")
    if allow_all:
        tips.append("输入 all 或 全部 表示全选")
    while True:
        text = read_input(f"{prompt}（{'；'.join(tips)}）")
        if allow_all and text.lower() in ("all", "全部"):
            return list(options)
        tokens = [token.strip() for token in re.split(r"[,，]", text) if token.strip()]
        if not tokens:
            print("输入无效：不能为空。")
            continue
        if not multiple and len(tokens) > 1:
            print("输入无效：只能选择一项。")
            continue
        selected = []
        error = None
        for token in tokens:
            if token in options:
                item = token
            elif token.isdigit() and 1 <= int(token) <= len(options):
                item = options[int(token) - 1]
            else:
                error = f"输入无效：'{token}' 不是有效的选项。"
                break
            if item not in selected:
                selected.append(item)
        if error:
            print(error)
            continue
        return selected


def ask_file(prompt, extensions=None, must_exist=True):
    """询问文件路径，校验存在性与扩展名。"""
    while True:
        text = read_input(prompt).strip('"').strip("'")
        if not text:
            print("输入无效：路径不能为空。")
            continue
        if must_exist and not os.path.isfile(text):
            print("输入无效：文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(text)[1].lower() not in extensions:
            print(f"输入无效：仅支持以下格式：{', '.join(extensions)}")
            continue
        return text
