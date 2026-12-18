"""Input validation helpers and control-flow exceptions for the interactive CLI."""

import math
import re
from typing import Any, List, Optional, Sequence

import pandas as pd

MAIN_MENU_COUNT = 6


class BackToMain(Exception):
    """User requested to return to the main menu."""


class ExitProgram(Exception):
    """User requested to exit the program."""


class ShowHistory(Exception):
    """User requested to view the operation history."""


class SwitchMenu(Exception):
    """User jumped directly to another main-menu function."""

    def __init__(self, target: int) -> None:
        super().__init__(target)
        self.target = target


def print_title(title: str) -> None:
    print("\n" + "=" * 56)
    print(f"  {title}")
    print("=" * 56)


def print_options(options: Sequence[str], zero_label: str = "返回上级菜单") -> None:
    for index, option in enumerate(options, start=1):
        print(f"  {index}. {option}")
    print(f"  0. {zero_label}")


def print_error(message: str) -> None:
    print(f"错误：{message}")


def print_dataframe(df: pd.DataFrame, max_rows: int = 20) -> None:
    if df.empty:
        print("（无数据）")
        return
    with pd.option_context("display.max_columns", None,
                           "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")


def ask_menu(count: int, prompt: str = "请输入选项编号: ") -> int:
    """Read a menu choice. Returns 0 for back/exit, otherwise 1..count.

    Global commands: q (exit), h (history), m (main menu), m<n> (jump to main function n).
    """
    while True:
        raw = input(prompt).strip().lower()
        if raw in ("q", "quit", "exit"):
            raise ExitProgram()
        if raw == "h":
            raise ShowHistory()
        if raw == "m":
            raise BackToMain()
        if len(raw) > 1 and raw[0] == "m" and raw[1:].isdigit():
            target = int(raw[1:])
            if 1 <= target <= MAIN_MENU_COUNT:
                raise SwitchMenu(target)
            print(f"输入无效：主菜单编号应在 1 到 {MAIN_MENU_COUNT} 之间。")
            continue
        if raw == "0":
            return 0
        if raw.isdigit() and 1 <= int(raw) <= count:
            return int(raw)
        print(f"输入无效：请输入 0 到 {count} 之间的编号。")


def pick_option(options: Sequence[str], title: Optional[str] = None) -> Optional[int]:
    """Show options and return the 0-based index chosen, or None if cancelled."""
    if title:
        print(title)
    print_options(options)
    choice = ask_menu(len(options))
    return None if choice == 0 else choice - 1


def ask_text(prompt: str, allow_empty: bool = False, strip: bool = True) -> str:
    while True:
        raw = input(prompt)
        value = raw.strip() if strip else raw
        if value or allow_empty:
            return value
        print("输入不能为空，请重新输入。")


def ask_int(prompt: str, min_value: Optional[int] = None,
            max_value: Optional[int] = None, default: Optional[int] = None) -> int:
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, min_value: Optional[float] = None,
              default: Optional[float] = None) -> float:
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        return value


def ask_yes_no(prompt: str) -> bool:
    while True:
        raw = input(prompt).strip().lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def resolve_items(raw: str, options: Sequence[Any]) -> List[Any]:
    """Resolve comma-separated field names or 1-based numbers to original option objects."""
    tokens = [token.strip() for token in re.split(r"[,，]", raw) if token.strip()]
    if not tokens:
        raise ValueError("输入不能为空。")
    result: List[Any] = []
    for token in tokens:
        matched = None
        for option in options:
            if str(option) == token:
                matched = option
                break
        if matched is None and token.isdigit():
            index = int(token)
            if 1 <= index <= len(options):
                matched = options[index - 1]
        if matched is None:
            raise ValueError(f"'{token}' 不是有效的字段名或编号。")
        if matched not in result:
            result.append(matched)
    return result


def ask_items(prompt: str, options: Sequence[Any], single: bool = False,
              allow_empty: bool = False) -> List[Any]:
    while True:
        raw = input(prompt).strip()
        if not raw and allow_empty:
            return []
        try:
            items = resolve_items(raw, options)
            if single and len(items) != 1:
                raise ValueError("请只选择一个字段。")
            return items
        except ValueError as exc:
            print(f"输入无效：{exc}")
