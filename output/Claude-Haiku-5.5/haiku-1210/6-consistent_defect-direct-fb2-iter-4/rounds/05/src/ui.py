"""Console interaction helpers with input validation and Chinese prompts."""

from __future__ import annotations

import math
from typing import Dict, Optional

import pandas as pd

MODULE_KEYS = ("1", "2", "3", "4", "5", "6")
MENU_COMMAND = "/menu"
GOTO_COMMAND = "/goto"


class BackToMain(Exception):
    """The user asked to return to the main menu."""


class JumpTo(Exception):
    """The user asked to switch directly to another module."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


class ExitProgram(Exception):
    """The input stream was closed; the program should terminate."""


def print_info(message: str) -> None:
    print(f"[提示] {message}")


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def print_title(title: str) -> None:
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def read_input(prompt: str) -> str:
    """Read raw user input. Handles global navigation commands.

    '/menu' returns to the main menu; '/goto N' switches module directly.
    """
    while True:
        try:
            raw = input(prompt)
        except EOFError as exc:
            raise ExitProgram() from exc
        command = raw.strip().lower()
        if command == MENU_COMMAND:
            raise BackToMain()
        if command.startswith(GOTO_COMMAND):
            target = command[len(GOTO_COMMAND):].strip()
            if target in MODULE_KEYS:
                raise JumpTo(target)
            print_error("跳转指令无效，请使用 /goto 1~6（1数据导入 2格式操作 3数据清洗 4统计分析 5拆分导出 6操作历史）。")
            continue
        return raw


def _with_default(prompt: str, default) -> str:
    if default is None:
        return prompt
    return f"{prompt.rstrip(': ')}（默认: {default}）: "


def ask_text(prompt: str, required: bool = True, default: Optional[str] = None) -> str:
    while True:
        text = read_input(_with_default(prompt, default)).strip()
        if not text:
            if default is not None:
                return str(default)
            if required:
                print_error("输入不能为空，请重新输入。")
                continue
        return text


def ask_int(prompt: str, default: Optional[int] = None, minimum: Optional[int] = None,
            maximum: Optional[int] = None) -> int:
    while True:
        text = read_input(_with_default(prompt, default)).strip()
        if not text:
            if default is not None:
                return int(default)
            print_error("输入不能为空，请重新输入。")
            continue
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


def ask_float(prompt: str, default: Optional[float] = None, minimum: Optional[float] = None) -> float:
    while True:
        text = read_input(_with_default(prompt, default)).strip()
        if not text:
            if default is not None:
                return float(default)
            print_error("输入不能为空，请重新输入。")
            continue
        try:
            value = float(text)
        except ValueError:
            print_error("请输入有效的数值。")
            continue
        if not math.isfinite(value):
            print_error("数值必须为有限数。")
            continue
        if minimum is not None and value < minimum:
            print_error(f"输入值不能小于 {minimum}。")
            continue
        return value


def ask_choice(prompt: str, options: Dict[str, str], default: Optional[str] = None) -> str:
    """Show numbered options and return the selected key."""
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        text = read_input(_with_default(prompt, default)).strip()
        if not text and default is not None:
            return default
        if text in options:
            return text
        print_error("选项编号无效，请重新输入。")


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        text = read_input(f"{prompt} [{hint}]: ").strip().lower()
        if not text:
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def print_frame(frame: Optional[pd.DataFrame], max_rows: int = 50) -> None:
    if frame is None or frame.empty:
        print_info("结果为空。")
        return
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(frame.head(max_rows).to_string(index=False))
    if len(frame) > max_rows:
        print_info(f"仅显示前 {max_rows} 行，共 {len(frame)} 行。")
