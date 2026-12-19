"""命令行输入校验模块。所有用户输入均在此进行合法性检查，错误输入给出中文提示。"""

import os
import re

import pandas as pd


class NavigationJump(Exception):
    """用户输入 :目标 时抛出，用于在功能之间直接跳转而无需返回主菜单。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class ExitProgram(Exception):
    """输入流结束或用户请求退出时抛出。"""


def read_input(prompt=""):
    """读取一行输入。以 ':' 开头的输入视为功能跳转指令。"""
    try:
        raw = input(prompt)
    except EOFError as exc:
        raise ExitProgram() from exc
    raw = raw.strip()
    if raw.startswith(":"):
        raise NavigationJump(raw[1:].strip().lower())
    return raw


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：请输入不大于 {max_value} 的整数。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    hint = "Y/n" if default else "y/N"
    while True:
        raw = read_input(f"{prompt} ({hint}): ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y（是）或 n（否）。")


def ask_choice(prompt, choices, default=None):
    """从候选列表中选择，可输入编号或名称。"""
    if not choices:
        raise ValueError("没有可选项。")
    for idx, label in enumerate(choices, 1):
        print(f"  {idx}. {label}")
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1]
        if raw in choices:
            return raw
        print("输入无效：请输入有效的选项编号或名称。")


def ask_text(prompt, default=None, allow_empty=False):
    while True:
        raw = read_input(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入无效：该项不能为空。")
            continue
        return raw


def ask_path(prompt, must_exist=True, extensions=None):
    while True:
        raw = read_input(prompt).strip('"').strip("'")
        if raw == "":
            print("输入无效：路径不能为空。")
            continue
        if must_exist and not os.path.isfile(raw):
            print(f"输入无效：文件不存在：{raw}")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"输入无效：仅支持以下格式：{'、'.join(extensions)}")
            continue
        return raw


def _column_candidates(df, numeric=False):
    cols = list(df.columns)
    if numeric:
        cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]
    return cols


def _show_columns(columns):
    for idx, col in enumerate(columns, 1):
        print(f"  {idx}. {col}")


def ask_column(df, prompt, numeric=False):
    """选择单个字段，返回字段名（原始类型）。"""
    cols = _column_candidates(df, numeric)
    if not cols:
        if numeric:
            raise ValueError("当前数据中没有符合要求的数值型字段。")
        raise ValueError("当前数据中没有可用字段。")
    _show_columns(cols)
    lookup = {str(c): c for c in cols}
    while True:
        raw = read_input(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(cols):
            return cols[int(raw) - 1]
        if raw in lookup:
            return lookup[raw]
        print("输入无效：请输入字段编号或字段名称。")


def ask_columns(df, prompt, numeric=False, min_count=1):
    """选择多个字段（逗号分隔），返回字段名列表。"""
    cols = _column_candidates(df, numeric)
    if not cols:
        if numeric:
            raise ValueError("当前数据中没有符合要求的数值型字段。")
        raise ValueError("当前数据中没有可用字段。")
    _show_columns(cols)
    lookup = {str(c): c for c in cols}
    while True:
        raw = read_input(prompt)
        parts = [p.strip() for p in re.split(r"[,，]", raw) if p.strip()]
        selected = []
        valid = True
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(cols):
                col = cols[int(part) - 1]
            elif part in lookup:
                col = lookup[part]
            else:
                print(f"输入无效：字段 “{part}” 不存在或不符合要求。")
                valid = False
                break
            if col not in selected:
                selected.append(col)
        if not valid:
            continue
        if len(selected) < min_count:
            print(f"输入无效：至少需要选择 {min_count} 个字段。")
            continue
        return selected
