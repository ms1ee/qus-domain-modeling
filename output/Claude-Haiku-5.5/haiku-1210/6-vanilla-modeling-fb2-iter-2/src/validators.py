"""命令行输入校验工具（所有提示信息均为中文）。"""

import math
import os

import pandas as pd

from analysis import is_numeric_column


def ask_text(prompt, allow_empty=False):
    """读取文本输入，去除首尾空白；可选是否允许为空。"""
    while True:
        raw = input(prompt).strip()
        if raw or allow_empty:
            return raw
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    """读取整数输入，支持默认值与范围校验。"""
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_float(prompt, default=None, min_value=None, max_value=None):
    """读取浮点数输入，支持默认值与范围校验。"""
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入值必须为有限数字，请重新输入。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def ask_choice(prompt, choices, default=None):
    """从给定选项中读取输入。choices 为 {代码: 中文说明}，返回代码（小写）。"""
    hint = "、".join(f"{k}({v})" for k, v in choices.items())
    while True:
        raw = input(prompt).strip().lower()
        if raw == "" and default is not None:
            return default
        if raw in choices:
            return raw
        print(f"无效选项，可选值：{hint}")


def ask_yes_no(prompt, default=False):
    """读取是/否输入。"""
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{prompt} {suffix}: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_column(df, prompt, numeric=False):
    """让用户通过字段名称或序号选择字段。numeric=True 时要求为数值型字段。"""
    names = {str(c): c for c in df.columns}
    print("可选字段：")
    for i, col in enumerate(df.columns, 1):
        print(f"  {i}. {col}")
    while True:
        raw = input(prompt).strip()
        if raw in names:
            col = names[raw]
        elif raw.isdigit() and 1 <= int(raw) <= len(df.columns):
            col = df.columns[int(raw) - 1]
        else:
            print("字段不存在，请输入字段名称或序号。")
            continue
        if numeric and not is_numeric_column(df[col]):
            print("该字段不是数值型字段，请重新选择。")
            continue
        return col


def ask_file_path(prompt, extensions=None, must_exist=True):
    """读取文件路径并校验扩展名与存在性，返回绝对路径。"""
    while True:
        raw = input(prompt).strip().strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        path = os.path.abspath(os.path.expanduser(raw))
        if extensions and os.path.splitext(path)[1].lower() not in extensions:
            print("文件格式不支持，支持的格式：" + "、".join(extensions))
            continue
        if must_exist and not os.path.isfile(path):
            print("文件不存在，请重新输入。")
            continue
        return path
