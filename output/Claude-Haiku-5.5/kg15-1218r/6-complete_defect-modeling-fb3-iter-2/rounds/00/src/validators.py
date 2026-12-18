"""命令行输入校验工具，所有错误提示均为中文。"""
from __future__ import annotations

import math
import os
import re

YES_VALUES = {"y", "yes", "是", "1"}
NO_VALUES = {"n", "no", "否", "0"}


class JumpRequest(Exception):
    """用户输入快捷命令（/m、/q、/1~/6）时抛出，用于在任意位置直接跳转。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


def ask(prompt: str) -> str:
    """统一的输入入口：去除首尾空白，并解析快捷跳转命令。"""
    raw = input(prompt).strip()
    if raw.startswith("/"):
        cmd = raw[1:].strip().lower()
        if cmd == "m":
            raise JumpRequest("main")
        if cmd == "q":
            raise JumpRequest("exit")
        if cmd.isdigit():
            raise JumpRequest(cmd)
    return raw


def prompt_text(prompt: str, default: str | None = None, allow_empty: bool = False) -> str:
    while True:
        raw = ask(prompt)
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入错误：输入不能为空，请重新输入。")


def prompt_file(prompt: str, extensions: list[str] | None = None) -> str:
    while True:
        raw = prompt_text(prompt).strip('"').strip("'")
        if not os.path.isfile(raw):
            print("输入错误：文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"输入错误：仅支持以下格式：{'、'.join(extensions)}。")
            continue
        return raw


def prompt_int(prompt: str, min_value: int | None = None,
               max_value: int | None = None, default: int | None = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：数值不能大于 {max_value}。")
            continue
        return value


def prompt_float(prompt: str, min_value: float | None = None,
                 max_value: float | None = None, default: float | None = None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入错误：请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：数值不能大于 {max_value}。")
            continue
        return value


def prompt_choice(prompt: str, options: list[str]) -> int:
    """展示编号选项，返回用户所选选项的 0 基索引。"""
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print(f"输入错误：请输入 1 到 {len(options)} 之间的编号。")


def prompt_yes_no(prompt: str, default: bool = False) -> bool:
    while True:
        raw = ask(prompt).lower()
        if raw == "":
            return default
        if raw in YES_VALUES:
            return True
        if raw in NO_VALUES:
            return False
        print("输入错误：请输入 y（是）或 n（否）。")


def parse_columns(raw: str, columns: list[str]) -> list[str]:
    """解析字段输入（支持字段名或编号，逗号分隔），非法时抛出 ValueError。"""
    items = [x.strip() for x in re.split(r"[,，]", raw) if x.strip()]
    result: list[str] = []
    for item in items:
        if item in columns:
            name = item
        elif item.isdigit():
            idx = int(item)
            if not 1 <= idx <= len(columns):
                raise ValueError(f"字段编号 {idx} 超出范围（共 {len(columns)} 个字段）。")
            name = columns[idx - 1]
        else:
            raise ValueError(f"字段不存在：{item}")
        if name not in result:
            result.append(name)
    return result


def prompt_columns(prompt: str, columns: list[str], min_count: int = 1,
                   max_count: int | None = None) -> list[str]:
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    while True:
        raw = ask(prompt)
        try:
            chosen = parse_columns(raw, columns)
        except ValueError as exc:
            print(f"输入错误：{exc}")
            continue
        if len(chosen) < min_count:
            print(f"输入错误：至少需要选择 {min_count} 个字段。")
            continue
        if max_count is not None and len(chosen) > max_count:
            print(f"输入错误：最多只能选择 {max_count} 个字段。")
            continue
        return chosen


def prompt_column(prompt: str, columns: list[str]) -> str:
    return prompt_columns(prompt, columns, min_count=1, max_count=1)[0]
