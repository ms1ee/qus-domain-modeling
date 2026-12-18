"""Shared command-line helpers: input validation, navigation and printing."""

from __future__ import annotations

import math
import re
from typing import List, Optional, Sequence

NAV_COMMANDS = {"b": "back", "m": "main", "q": "quit"}
MODULE_COUNT = 6
YES_WORDS = {"y", "yes", "是", "1"}
NO_WORDS = {"n", "no", "否", "0"}


class Navigate(BaseException):
    """Navigation signal raised by user commands (b / m / q / @N).

    Derives from BaseException so that generic error handlers never swallow it.
    """

    def __init__(self, action: str, target: Optional[int] = None) -> None:
        super().__init__(action)
        self.action = action
        self.target = target


def print_title(text: str) -> None:
    print()
    print("=" * 60)
    print(f" {text}")
    print("=" * 60)


def print_info(text: str) -> None:
    print(f"[提示] {text}")


def print_error(text: str) -> None:
    print(f"[错误] {text}")


def print_options(options: Sequence[str]) -> None:
    for index, option in enumerate(options, start=1):
        print(f"  {index}. {option}")


def print_table(df, max_rows: int = 200) -> None:
    """Print a pandas DataFrame without index, truncating very long tables."""
    if df.empty:
        print("（无数据）")
        return
    if len(df) > max_rows:
        print(df.head(max_rows).to_string(index=False))
        print_info(f"仅显示前 {max_rows} 行，共 {len(df)} 行。")
    else:
        print(df.to_string(index=False))


def _read(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        raise Navigate("quit")


def ask(prompt: str) -> str:
    """Read input that supports navigation commands.

    b -> back to the parent menu, m -> main menu, q -> quit,
    @N -> jump directly to module N (1-6).
    """
    while True:
        raw = _read(prompt)
        lowered = raw.lower()
        if lowered in NAV_COMMANDS:
            raise Navigate(NAV_COMMANDS[lowered])
        if raw.startswith("@"):
            digits = raw[1:]
            if digits.isdigit() and 1 <= int(digits) <= MODULE_COUNT:
                raise Navigate("jump", int(digits))
            print_error(f"模块编号无效，请输入 @1 至 @{MODULE_COUNT} 之间的编号。")
            continue
        return raw


def ask_text(prompt: str, allow_empty: bool = False, default: Optional[str] = None) -> str:
    """Read free text (no navigation commands are intercepted)."""
    while True:
        raw = _read(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print_error("输入不能为空，请重新输入。")
            continue
        return raw


def ask_int(prompt: str, default: Optional[int] = None,
            minimum: Optional[int] = None, maximum: Optional[int] = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            print_error("输入不能为空，请输入整数。")
            continue
        try:
            value = int(raw)
        except ValueError:
            print_error("输入无效，请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print_error(f"输入无效，请输入不小于 {minimum} 的整数。")
            continue
        if maximum is not None and value > maximum:
            print_error(f"输入无效，请输入不大于 {maximum} 的整数。")
            continue
        return value


def ask_float(prompt: str, default: Optional[float] = None,
              minimum: Optional[float] = None, maximum: Optional[float] = None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            print_error("输入不能为空，请输入数值。")
            continue
        try:
            value = float(raw)
        except ValueError:
            print_error("输入无效，请输入数值。")
            continue
        if not math.isfinite(value):
            print_error("输入无效，请输入有限的数值。")
            continue
        if minimum is not None and value < minimum:
            print_error(f"输入无效，请输入不小于 {minimum} 的数值。")
            continue
        if maximum is not None and value > maximum:
            print_error(f"输入无效，请输入不大于 {maximum} 的数值。")
            continue
        return value


def ask_yes_no(prompt: str, default: Optional[bool] = None) -> bool:
    while True:
        raw = ask(prompt).lower()
        if raw == "" and default is not None:
            return default
        if raw in YES_WORDS:
            return True
        if raw in NO_WORDS:
            return False
        print_error("输入无效，请输入 y（是）或 n（否）。")


def ask_option(prompt: str, options: Sequence[str], default: Optional[int] = None) -> int:
    """Show numbered options and return the 0-based index of the selection."""
    if not options:
        raise ValueError("没有可选项。")
    print_options(options)
    default_one_based = default + 1 if default is not None else None
    choice = ask_int(prompt, default=default_one_based, minimum=1, maximum=len(options))
    return choice - 1


def ask_column(columns: Sequence[str], prompt: str = "请选择字段（输入编号或字段名）: ") -> str:
    names = [str(c) for c in columns]
    if not names:
        raise ValueError("当前数据没有可选字段。")
    print_options(names)
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(names):
            return names[int(raw) - 1]
        if raw in names:
            return raw
        print_error("字段不存在，请输入有效的编号或字段名。")


def ask_columns(columns: Sequence[str], prompt: str) -> List[str]:
    names = [str(c) for c in columns]
    if not names:
        raise ValueError("当前数据没有可选字段。")
    print_options(names)
    while True:
        raw = ask(prompt)
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        if not tokens:
            print_error("请至少选择一个字段。")
            continue
        selected: List[str] = []
        valid = True
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(names):
                name = names[int(token) - 1]
            elif token in names:
                name = token
            else:
                print_error(f"字段不存在：{token}")
                valid = False
                break
            if name not in selected:
                selected.append(name)
        if valid:
            return selected
