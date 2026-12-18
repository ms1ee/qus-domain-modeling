"""命令行输入校验：所有用户输入均经过有效性检查，错误提示为中文。"""
import math
import os
import re

import pandas as pd


class NavigationRequest(Exception):
    """导航请求：target 为 'main' 表示返回主菜单，为 1~6 表示直接切换功能。"""

    def __init__(self, target):
        super().__init__(str(target))
        self.target = target


_JUMP_PATTERN = re.compile(r"^#([1-6])$")


def read_input(prompt):
    """读取一行输入；'b' 返回主菜单，'#n' 直接切换到功能 n。"""
    raw = input(prompt).strip()
    if raw.lower() == "b":
        raise NavigationRequest("main")
    match = _JUMP_PATTERN.match(raw)
    if match:
        raise NavigationRequest(int(match.group(1)))
    return raw


def _hint(default):
    return "" if default is None else f"（默认 {default}）"


def ask_text(prompt, default=None, allow_empty=False):
    while True:
        raw = read_input(f"{prompt}{_hint(default)}: ")
        if raw:
            return raw
        if default is not None:
            return str(default)
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def ask_int(prompt, default=None, min_value=None, max_value=None):
    while True:
        raw = read_input(f"{prompt}{_hint(default)}: ")
        if raw == "" and default is not None:
            return int(default)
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


def ask_float(prompt, default=None, min_value=None):
    while True:
        raw = read_input(f"{prompt}{_hint(default)}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入值必须为有限数值。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        return value


def ask_yes_no(prompt, default=True):
    hint = "Y/n" if default else "y/N"
    while True:
        raw = read_input(f"{prompt}（{hint}）: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_path(prompt, must_exist=True, extensions=None):
    while True:
        raw = read_input(f"{prompt}: ").strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if must_exist and not os.path.exists(raw):
            print("文件或路径不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"文件格式不正确，支持的格式：{', '.join(extensions)}")
            continue
        return raw


def _candidate_columns(df, numeric=False):
    return [c for c in df.columns if not numeric or pd.api.types.is_numeric_dtype(df[c])]


def _resolve_column(candidates, raw):
    for col in candidates:
        if str(col) == raw:
            return col
    if raw.isdigit():
        idx = int(raw)
        if 1 <= idx <= len(candidates):
            return candidates[idx - 1]
    return None


def _print_columns(candidates):
    print("可选字段：")
    for i, col in enumerate(candidates, 1):
        print(f"  {i}. {col}")


def ask_column(df, prompt, numeric=False):
    candidates = _candidate_columns(df, numeric)
    if not candidates:
        raise ValueError("没有符合条件的字段可供选择。")
    _print_columns(candidates)
    while True:
        raw = read_input(f"{prompt}（输入编号或字段名）: ")
        col = _resolve_column(candidates, raw)
        if col is not None:
            return col
        print("字段无效，请输入列表中的编号或字段名。")


def ask_columns(df, prompt, numeric=False):
    candidates = _candidate_columns(df, numeric)
    if not candidates:
        raise ValueError("没有符合条件的字段可供选择。")
    _print_columns(candidates)
    while True:
        raw = read_input(f"{prompt}（多个字段用逗号分隔，输入编号或字段名）: ")
        parts = [p.strip() for p in re.split(r"[,，]", raw) if p.strip()]
        if not parts:
            print("请至少输入一个字段。")
            continue
        resolved = []
        for part in parts:
            col = _resolve_column(candidates, part)
            if col is None:
                resolved = None
                print(f"字段无效：{part}，请重新输入。")
                break
            if col not in resolved:
                resolved.append(col)
        if resolved:
            return resolved
