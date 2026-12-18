"""Command-line input/output helpers with Chinese validation messages."""
import os
import re
from typing import List, Optional, Sequence

from models import Menu

NAV_PREFIX = "@"
NAV_TARGETS = ("1", "2", "3", "4", "5", "6")
TRUE_TEXTS = {"y", "yes", "是", "1"}
FALSE_TEXTS = {"n", "no", "否", "0"}


class NavigateSignal(Exception):
    """Raised when the user asks to jump directly to another main function."""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


class ExitApplication(Exception):
    """Raised when the user asks to quit the program."""


def print_info(message: str) -> None:
    print(message)


def print_error(message: str) -> None:
    print(f"[错误] {message}")


def print_menu(menu: Menu, back_label: str = "返回") -> None:
    width = 50
    print()
    print("=" * width)
    print(menu.title)
    print("-" * width)
    for item in menu.items:
        print(f"  {item.command}. {item.label}")
    print(f"  0. {back_label}")
    print("-" * width)
    print("提示：输入 @1~@6 可直接切换到对应功能")
    print("=" * width)


def _read_raw(prompt: str) -> str:
    return input(prompt).strip()


def _handle_navigation(raw: str) -> None:
    if raw.startswith(NAV_PREFIX):
        target = raw[len(NAV_PREFIX):].strip()
        if target in NAV_TARGETS:
            raise NavigateSignal(target)


def ask_choice(prompt: str, options: Sequence[str]) -> str:
    valid = [str(option) for option in options]
    while True:
        raw = _read_raw(prompt)
        _handle_navigation(raw)
        if raw in valid:
            return raw
        print_error(f"无效的选项“{raw}”，可选值为：{'、'.join(valid)}")


def ask_text(prompt: str, allow_empty: bool = False, default: Optional[str] = None) -> str:
    while True:
        raw = _read_raw(prompt)
        _handle_navigation(raw)
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print_error("输入不能为空，请重新输入。")


def ask_int(prompt: str, min_value: Optional[int] = None, max_value: Optional[int] = None,
            default: Optional[int] = None) -> int:
    while True:
        raw = _read_raw(prompt)
        _handle_navigation(raw)
        if not raw and default is not None:
            return default
        try:
            value = int(raw)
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


def ask_yes_no(prompt: str, default: Optional[bool] = None) -> bool:
    while True:
        raw = _read_raw(prompt).lower()
        _handle_navigation(raw)
        if not raw and default is not None:
            return default
        if raw in TRUE_TEXTS:
            return True
        if raw in FALSE_TEXTS:
            return False
        print_error("请输入 y（是）或 n（否）。")


def ask_file_path(prompt: str, must_exist: bool = True,
                  extensions: Optional[Sequence[str]] = None) -> str:
    while True:
        raw = ask_text(prompt).strip().strip('"').strip("'")
        if not raw:
            print_error("路径不能为空，请重新输入。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print_error(f"文件格式不支持，允许的扩展名为：{'、'.join(extensions)}")
            continue
        if must_exist and not os.path.isfile(raw):
            print_error("文件不存在，请检查路径后重新输入。")
            continue
        return os.path.abspath(raw)


def parse_index_selection(text: str, count: int, allow_all: bool = True) -> List[int]:
    """Parse selections such as '1,3', '2-4' or 'all' into sorted 0-based indices."""
    raw = text.strip().lower()
    if allow_all and raw in ("all", "全部", "*"):
        return list(range(count))
    indices = set()
    for part in re.split(r"[,，\s]+", raw):
        if not part:
            continue
        if re.fullmatch(r"\d+-\d+", part):
            start_text, end_text = part.split("-")
            start, end = int(start_text), int(end_text)
            if start > end:
                raise ValueError(f"范围“{part}”无效，起始编号不能大于结束编号。")
            numbers = range(start, end + 1)
        elif part.isdigit():
            numbers = [int(part)]
        else:
            raise ValueError(f"无法识别的编号“{part}”，请输入数字、范围（如 2-4）或 all。")
        for number in numbers:
            if not 1 <= number <= count:
                raise ValueError(f"编号 {number} 超出范围（1-{count}）。")
            indices.add(number - 1)
    if not indices:
        raise ValueError("未选择任何编号。")
    return sorted(indices)


def ask_index_selection(prompt: str, count: int, allow_all: bool = True) -> List[int]:
    while True:
        raw = ask_text(prompt)
        try:
            return parse_index_selection(raw, count, allow_all)
        except ValueError as exc:
            print_error(str(exc))
