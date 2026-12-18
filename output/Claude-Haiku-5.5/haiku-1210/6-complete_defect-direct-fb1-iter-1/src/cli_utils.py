"""Interactive input helpers with validation and Chinese error prompts."""
from __future__ import annotations

import re
from typing import List, Sequence


class NavigationSignal(BaseException):
    """Control-flow signal. Derives from BaseException so generic error handlers ignore it."""


class ReturnToMain(NavigationSignal):
    """Return to the main menu."""


class ExitProgram(NavigationSignal):
    """Exit the whole program."""


class JumpTo(NavigationSignal):
    """Jump directly to another top-level module (typed as '#编号')."""

    def __init__(self, index: int) -> None:
        super().__init__(index)
        self.index = index


_MAIN_KEYWORDS = {"m", "main", "主菜单"}
_EXIT_KEYWORDS = {"q", "quit", "exit", "退出"}
_YES = {"y", "yes", "是"}
_NO = {"n", "no", "否"}


def ask(prompt: str) -> str:
    """Read one line. Handles global navigation commands (m / q / #编号)."""
    raw = input(prompt).strip()
    lowered = raw.lower()
    if lowered in _MAIN_KEYWORDS:
        raise ReturnToMain()
    if lowered in _EXIT_KEYWORDS:
        raise ExitProgram()
    if raw.startswith("#"):
        digits = raw[1:].strip()
        if digits.isdigit():
            raise JumpTo(int(digits))
    return raw


def ask_optional(prompt: str) -> str:
    """Read one line which may be empty."""
    return ask(prompt)


def ask_text(prompt: str) -> str:
    """Read a non-empty line."""
    while True:
        raw = ask(prompt)
        if raw:
            return raw
        print("输入不能为空，请重新输入。")


def ask_int(prompt: str, minimum: int, maximum: int, default: int = None) -> int:
    """Read an integer within [minimum, maximum]. Blank input returns default if given."""
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if not minimum <= value <= maximum:
            print(f"输入无效：请输入 {minimum} 到 {maximum} 之间的整数。")
            continue
        return value


def ask_yes_no(prompt: str) -> bool:
    """Read a yes/no answer."""
    while True:
        raw = ask(prompt).lower()
        if raw in _YES:
            return True
        if raw in _NO:
            return False
        print("输入无效：请输入 y(是) 或 n(否)。")


def _print_items(title: str, items: Sequence[str]) -> None:
    print(title)
    for i, item in enumerate(items, 1):
        print(f"  {i}. {item}")


def select_item(title: str, items: Sequence[str]) -> str:
    """Let the user choose one item by number or exact name."""
    if not items:
        raise ValueError("没有可选项")
    items = [str(i) for i in items]
    _print_items(title, items)
    while True:
        raw = ask("请输入编号或名称: ")
        if raw.isdigit():
            index = int(raw)
            if 1 <= index <= len(items):
                return items[index - 1]
            print("输入无效：编号超出范围。")
            continue
        if raw in items:
            return raw
        print("输入无效：请输入列表中的编号或名称。")


def select_multi(title: str, items: Sequence[str]) -> List[str]:
    """Let the user choose several items: numbers separated by commas, or 'all' / '全部'."""
    if not items:
        raise ValueError("没有可选项")
    items = [str(i) for i in items]
    _print_items(title, items)
    while True:
        raw = ask("请输入编号（逗号分隔，如 1,3；输入 all 或 全部 选择全部）: ")
        if raw.lower() in ("all", "全部"):
            return list(items)
        parts = [p for p in re.split(r"[,，\s]+", raw) if p]
        if not parts:
            print("输入无效：至少选择一项。")
            continue
        selected: List[str] = []
        valid = True
        for part in parts:
            if not part.isdigit() or not 1 <= int(part) <= len(items):
                print(f"输入无效：编号 {part} 不存在。")
                valid = False
                break
            item = items[int(part) - 1]
            if item not in selected:
                selected.append(item)
        if valid and selected:
            return selected
