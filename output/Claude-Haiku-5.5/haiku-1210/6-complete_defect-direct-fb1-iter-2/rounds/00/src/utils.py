"""Shared command-line input helpers with validation and Chinese prompts."""

import re
from typing import Any, List, Sequence


class NavigateRequest(Exception):
    """Raised when the user types g1..g6 to jump directly to another module."""

    def __init__(self, target: int) -> None:
        super().__init__(f"跳转到模块 {target}")
        self.target = target


class ReturnToMain(Exception):
    """Raised when the user types m to return to the main menu."""


_NAV_PATTERN = re.compile(r"^g([1-6])$", re.IGNORECASE)


def read_input(prompt: str) -> str:
    """Read one line from the user, handling global navigation commands."""
    raw = input(prompt).strip()
    nav = _NAV_PATTERN.match(raw)
    if nav:
        raise NavigateRequest(int(nav.group(1)))
    if raw.lower() == "m":
        raise ReturnToMain()
    return raw


def prompt_text(prompt: str, allow_empty: bool = False) -> str:
    """Prompt until a non-empty (or allowed empty) string is entered."""
    while True:
        raw = read_input(prompt)
        if raw or allow_empty:
            return raw
        print("输入不能为空，请重新输入。")


def prompt_int(prompt: str, min_value: int = None, max_value: int = None, default: int = None) -> int:
    """Prompt until a valid integer inside the given range is entered."""
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入有效的整数，请重新输入。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入值不能小于 {min_value}，请重新输入。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入值不能大于 {max_value}，请重新输入。")
            continue
        return value


def prompt_yes_no(prompt: str, default: bool = False) -> bool:
    """Prompt for a yes/no answer. Empty input returns the default."""
    truthy = {"y", "yes", "是"}
    falsy = {"n", "no", "否"}
    while True:
        raw = read_input(prompt).lower()
        if raw == "":
            return default
        if raw in truthy:
            return True
        if raw in falsy:
            return False
        print("请输入 y(是) 或 n(否)。")


def prompt_choice(title: str, options: Sequence[str]) -> int:
    """Show numbered options and return the 0-based index of the chosen one."""
    print(title)
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        raw = read_input(f"请输入选项编号(1-{len(options)}): ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print("选项编号无效，请重新输入。")


def parse_index_list(text: str, count: int) -> List[int]:
    """Parse '1,3', '2' or 'all' into a list of 0-based indices."""
    raw = text.strip().lower()
    if raw in ("all", "全部"):
        return list(range(count))
    tokens = [t for t in re.split(r"[,，\s]+", raw) if t]
    if not tokens:
        raise ValueError("请输入至少一个工作表编号。")
    indices: List[int] = []
    for token in tokens:
        if not token.isdigit() or not (1 <= int(token) <= count):
            raise ValueError(f"工作表编号 '{token}' 无效，应为 1-{count} 之间的整数。")
        idx = int(token) - 1
        if idx not in indices:
            indices.append(idx)
    return indices


def parse_column_list(text: str, candidates: Sequence[Any]) -> List[Any]:
    """Parse comma-separated column numbers or names (or 'all') against candidates."""
    raw = text.strip()
    if raw.lower() in ("all", "全部"):
        return list(candidates)
    tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
    if not tokens:
        raise ValueError("请至少选择一个字段。")
    lookup = {str(c): c for c in candidates}
    result: List[Any] = []
    for token in tokens:
        if token.isdigit() and 1 <= int(token) <= len(candidates):
            item = candidates[int(token) - 1]
        elif token in lookup:
            item = lookup[token]
        else:
            raise ValueError(f"字段 '{token}' 不存在或不符合当前操作要求。")
        if item not in result:
            result.append(item)
    return result
