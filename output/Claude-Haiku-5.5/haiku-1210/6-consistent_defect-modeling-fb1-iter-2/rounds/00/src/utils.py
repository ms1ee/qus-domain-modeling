"""控制台交互工具：输入校验、选项选择、结果打印与输出目录管理。"""

from __future__ import annotations

import math
import os
import re
from typing import Any, Sequence

import pandas as pd

OUTPUT_DIR = "output"
JUMP_TARGETS = ("1", "2", "3", "4", "5", "h", "m")


class UserExit(Exception):
    """用户请求退出程序。"""


class JumpRequest(Exception):
    """用户通过全局命令直接切换功能（/1-/5、/h、/m）。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def print_success(message: str) -> None:
    print(f"[成功] {message}")


def print_info(message: str = "") -> None:
    print(message)


def print_title(title: str) -> None:
    print(f"\n----- {title} -----")


def print_dataframe(df: pd.DataFrame, max_rows: int = 50) -> None:
    """打印数据表，超过 max_rows 行时只显示前若干行。"""
    if df.empty:
        print("(无数据)")
        return
    if len(df) > max_rows:
        print(df.head(max_rows).to_string(index=False))
        print(f"... 仅显示前 {max_rows} 行，共 {len(df)} 行")
    else:
        print(df.to_string(index=False))


def ask(prompt: str = "") -> str:
    """读取一行输入并去除首尾空白。

    以 "/" 开头的全局命令：/q 退出程序；/1-/5、/h、/m 直接切换功能。
    其他以 "/" 开头的文本按普通输入处理（例如 Linux 绝对路径）。
    """
    try:
        raw = input(prompt)
    except EOFError as exc:
        raise UserExit() from exc
    text = raw.strip()
    if text.startswith("/") and len(text) > 1:
        command = text[1:].strip().lower()
        if command == "q":
            raise UserExit()
        if command in JUMP_TARGETS:
            raise JumpRequest(command)
    return text


def ask_nonempty(prompt: str) -> str:
    while True:
        text = ask(prompt)
        if text:
            return text
        print_error("输入不能为空，请重新输入。")


def ask_text(prompt: str, default: str) -> str:
    """输入为空时返回默认值。"""
    text = ask(prompt)
    return text if text else default


def ask_int(prompt: str, default: int | None = None,
            minimum: int | None = None, maximum: int | None = None) -> int:
    while True:
        text = ask(prompt)
        if not text and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if minimum is not None and value < minimum:
            print_error(f"输入值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print_error(f"输入值不能大于 {maximum}。")
            continue
        return value


def ask_float(prompt: str, default: float | None = None,
              minimum: float | None = None, strict: bool = False) -> float:
    while True:
        text = ask(prompt)
        if not text and default is not None:
            return float(default)
        try:
            value = float(text)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print_error("请输入有限的数字。")
            continue
        if minimum is not None:
            if strict and value <= minimum:
                print_error(f"输入值必须大于 {minimum}。")
                continue
            if not strict and value < minimum:
                print_error(f"输入值不能小于 {minimum}。")
                continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        text = ask(f"{prompt}({hint}): ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def ask_option(prompt: str, options: Sequence[tuple[str, Any]]) -> Any:
    """展示带编号的选项列表，返回所选选项的值。"""
    for index, (label, _) in enumerate(options, start=1):
        print(f"  {index}. {label}")
    while True:
        text = ask(prompt)
        if text.isdigit() and 1 <= int(text) <= len(options):
            return options[int(text) - 1][1]
        print_error(f"请输入 1 到 {len(options)} 之间的编号。")


def ask_multi_option(prompt: str, options: Sequence[str], allow_all: bool = False) -> list[int]:
    """多选：返回所选项的 0 基索引列表（去重、保持输入顺序）。"""
    for index, label in enumerate(options, start=1):
        print(f"  {index}. {label}")
    while True:
        text = ask(prompt).lower()
        if allow_all and text == "all":
            return list(range(len(options)))
        tokens = [token for token in re.split(r"[,，\s]+", text) if token]
        if not tokens:
            print_error("请至少输入一个编号。")
            continue
        if all(token.isdigit() and 1 <= int(token) <= len(options) for token in tokens):
            picked: list[int] = []
            for token in tokens:
                index = int(token) - 1
                if index not in picked:
                    picked.append(index)
            return picked
        print_error(f"编号无效，请输入 1 到 {len(options)} 之间的编号（逗号分隔）。")


def ask_column(columns: Sequence[str], prompt: str) -> str:
    """选择字段：支持输入编号或字段名称。"""
    if not columns:
        raise ValueError("没有可选的字段。")
    for index, name in enumerate(columns, start=1):
        print(f"  {index}. {name}")
    while True:
        text = ask(prompt)
        if text.isdigit() and 1 <= int(text) <= len(columns):
            return columns[int(text) - 1]
        if text in columns:
            return text
        print_error("请输入有效的字段编号或字段名称。")


def ensure_output_dir(*parts: str) -> str:
    path = os.path.join(OUTPUT_DIR, *parts)
    os.makedirs(path, exist_ok=True)
    return path
