"""Console input validation helpers. All user-facing messages are in Chinese."""
from __future__ import annotations

import math
from typing import List, Optional, Sequence

import pandas as pd

MENU_MIN = 1
MENU_MAX = 6


class SwitchMenu(Exception):
    """Raised when the user asks to jump to a menu.

    target 0 -> main menu; 1-6 -> main-menu function with that number.
    """

    def __init__(self, target: int) -> None:
        super().__init__(target)
        self.target = target


class ExitProgram(Exception):
    """Raised when the program should terminate."""


def ask(prompt: str) -> str:
    """Read one line of input. Handles global navigation commands:
    'm'  -> return to the main menu
    '@N' -> jump directly to main-menu function N (1-6)
    """
    while True:
        try:
            text = input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitProgram()
        if text.lower() == "m":
            raise SwitchMenu(0)
        if text.startswith("@"):
            digits = text[1:]
            if digits.isdigit() and MENU_MIN <= int(digits) <= MENU_MAX:
                raise SwitchMenu(int(digits))
            print_error("无效的跳转命令，请输入 @1 至 @6 之间的功能编号。")
            continue
        return text


def is_numeric_series(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def print_title(title: str) -> None:
    print(f"\n===== {title} =====")


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def print_info(message: str) -> None:
    print(message)


def print_numbered(options: Sequence[str]) -> None:
    for index, option in enumerate(options, 1):
        print(f"  {index}. {option}")


def print_dataframe(df: pd.DataFrame, limit: Optional[int] = None) -> None:
    shown = df if limit is None else df.head(limit)
    with pd.option_context("display.max_columns", None, "display.width", 250):
        print(shown.to_string(index=False))
    if limit is not None and len(df) > limit:
        print(f"（仅显示前 {limit} 行，共 {len(df)} 行）")


def prompt_text(prompt: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    while True:
        text = ask(prompt)
        if text:
            return text
        if default is not None:
            return default
        if allow_empty:
            return ""
        print_error("输入不能为空，请重新输入。")


def prompt_int(prompt: str, default: Optional[int] = None,
               min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        text = ask(prompt)
        if not text and default is not None:
            return int(default)
        try:
            value = int(text)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def prompt_float(prompt: str, default: Optional[float] = None,
                 min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    while True:
        text = ask(prompt)
        if not text and default is not None:
            return float(default)
        try:
            value = float(text)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print_error("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def prompt_yes_no(prompt: str, default: bool = False) -> bool:
    while True:
        text = ask(prompt).lower()
        if not text:
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def prompt_index(prompt: str, options: Sequence[str]) -> int:
    """Show numbered options and return the chosen 0-based index."""
    print_numbered(options)
    return prompt_int(prompt, min_value=1, max_value=len(options)) - 1


def column_candidates(df: pd.DataFrame, numeric_only: bool = False) -> list:
    return [c for c in df.columns if not numeric_only or is_numeric_series(df[c])]


def _resolve_column(names: list, text: str):
    for name in names:
        if str(name) == text:
            return name
    if text.isdigit():
        index = int(text)
        if 1 <= index <= len(names):
            return names[index - 1]
    return None


def prompt_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False):
    names = column_candidates(df, numeric_only)
    if not names:
        raise ValueError("没有符合条件的字段。")
    print_numbered([str(n) for n in names])
    while True:
        text = ask(prompt)
        name = _resolve_column(names, text)
        if name is not None:
            return name
        print_error("字段不存在或编号超出范围，请输入正确的编号或字段名。")


def prompt_columns(df: pd.DataFrame, prompt: str, numeric_only: bool = False,
                   allow_empty: bool = False) -> List:
    names = column_candidates(df, numeric_only)
    if not names:
        if allow_empty:
            return []
        raise ValueError("没有符合条件的字段。")
    print_numbered([str(n) for n in names])
    while True:
        text = ask(prompt)
        if not text:
            if allow_empty:
                return []
            print_error("输入不能为空，请重新输入。")
            continue
        parts = [p.strip() for p in text.replace("，", ",").split(",") if p.strip()]
        resolved: list = []
        bad = None
        for part in parts:
            name = _resolve_column(names, part)
            if name is None:
                bad = part
                break
            if name not in resolved:
                resolved.append(name)
        if bad is not None:
            print_error(f"字段不存在: {bad}")
            continue
        return resolved
