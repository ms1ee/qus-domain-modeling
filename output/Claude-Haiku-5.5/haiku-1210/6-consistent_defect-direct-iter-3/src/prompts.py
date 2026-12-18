"""命令行交互输入与输入校验工具。"""
import math
import re

import pandas as pd
from pandas.api import types as ptypes

SWITCH_TARGETS = ("0", "1", "2", "3", "4", "5", "6")


class SwitchRequest(Exception):
    """用户输入 #n 快捷指令时抛出，由主循环捕获并直接跳转到对应功能。"""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def print_menu(title, labels):
    """打印菜单。labels: {编号: 名称}。"""
    print()
    print("=" * 44)
    print(f"  {title}")
    print("-" * 44)
    for key, label in labels.items():
        print(f"  {key}. {label}")
    print("=" * 44)


def read_input(prompt):
    """读取一行输入；若输入为 #0~#6 快捷指令则抛出 SwitchRequest。"""
    while True:
        raw = input(prompt).strip()
        if raw.startswith("#"):
            code = raw[1:].strip()
            if code in SWITCH_TARGETS:
                raise SwitchRequest(code)
            print("无效的快捷跳转指令，可用指令为 #0 至 #6。")
            continue
        return raw


def ask_choice(prompt, labels):
    """循环直到输入合法编号，返回编号字符串。"""
    while True:
        raw = read_input(prompt)
        if raw in labels:
            return raw
        print(f"输入无效，请输入以下编号之一：{'、'.join(labels)}")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    while True:
        raw = read_input(prompt)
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


def ask_float(prompt, min_value=None, exclusive_min=False):
    while True:
        raw = read_input(prompt)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入无效，请输入有限的数值。")
            continue
        if min_value is not None:
            if value < min_value or (exclusive_min and value == min_value):
                if exclusive_min:
                    print(f"输入无效，数值必须大于 {min_value}。")
                else:
                    print(f"输入无效，数值不能小于 {min_value}。")
                continue
        return value


def ask_text(prompt, allow_empty=False, default=None):
    while True:
        raw = read_input(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{prompt} {hint}：").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y（是）或 n（否）。")


def _is_numeric_col(series):
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def ask_columns(df, prompt, numeric_only=False, multi=True):
    """让用户通过序号或字段名选择字段，返回字段名列表。"""
    candidates = [c for c in df.columns if not numeric_only or _is_numeric_col(df[c])]
    if not candidates:
        raise ValueError("当前数据中没有符合条件的字段。")
    print("可选字段：")
    for i, col in enumerate(candidates, 1):
        print(f"  {i}. {col}")
    hint = "，多个字段用逗号分隔" if multi else ""
    while True:
        raw = read_input(f"{prompt}（输入序号或字段名{hint}）：")
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        if not tokens:
            print("输入不能为空，请重新输入。")
            continue
        if not multi and len(tokens) > 1:
            print("只能选择一个字段，请重新输入。")
            continue
        selected = []
        error = None
        for token in tokens:
            match = None
            if token.isdigit():
                idx = int(token)
                if 1 <= idx <= len(candidates):
                    match = candidates[idx - 1]
            if match is None:
                for col in candidates:
                    if str(col) == token:
                        match = col
                        break
            if match is None:
                error = f"无效字段：{token}"
                break
            if match not in selected:
                selected.append(match)
        if error:
            print(error)
            continue
        return selected
