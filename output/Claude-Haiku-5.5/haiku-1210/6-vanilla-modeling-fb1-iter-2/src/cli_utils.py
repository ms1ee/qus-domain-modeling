"""Input helpers with validation and Chinese prompts."""

import math
import os
from typing import List, Optional, Sequence, Tuple


class ReturnToMain(Exception):
    """Raised when the user asks to return to the main menu (input 'm')."""


class QuitProgram(Exception):
    """Raised when the user asks to quit the program (input 'q')."""


def print_title(text: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n{text}\n{line}")


def _read(prompt: str) -> str:
    raw = input(prompt).strip()
    lowered = raw.lower()
    if lowered == "m":
        raise ReturnToMain()
    if lowered == "q":
        raise QuitProgram()
    return raw


def ask_text(prompt: str, allow_empty: bool = False) -> str:
    while True:
        raw = _read(prompt)
        if raw or allow_empty:
            return raw
        print("输入错误：内容不能为空，请重新输入。")


def ask_int(prompt: str, min_value: Optional[int] = None,
            max_value: Optional[int] = None, default: Optional[int] = None) -> int:
    while True:
        raw = _read(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：请输入不大于 {max_value} 的整数。")
            continue
        return value


def ask_float(prompt: str, min_value: Optional[float] = None,
              default: Optional[float] = None) -> float:
    while True:
        raw = _read(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入有效的数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入错误：数字必须为有限值。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：请输入不小于 {min_value} 的数字。")
            continue
        return value


def ask_choice(title: str, options: Sequence[Tuple[str, str]]) -> str:
    """Show numbered options and return the key of the selected option."""
    print(title)
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    index = ask_int("请输入编号: ", 1, len(options))
    return options[index - 1][0]


def ask_yes_no(prompt: str) -> bool:
    while True:
        raw = _read(prompt).lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y（是）或 n（否）。")


def ask_existing_file(prompt: str, extensions: Optional[Tuple[str, ...]] = None) -> str:
    while True:
        raw = _read(prompt).strip('"').strip("'")
        if not raw:
            print("输入错误：文件路径不能为空。")
            continue
        path = os.path.abspath(raw)
        if not os.path.isfile(path):
            print("输入错误：文件不存在，请检查路径后重新输入。")
            continue
        if extensions and os.path.splitext(path)[1].lower() not in extensions:
            print(f"输入错误：仅支持以下格式：{', '.join(extensions)}")
            continue
        return path


def ask_index_list(prompt: str, count: int, min_count: int = 1,
                   max_count: Optional[int] = None, allow_empty: bool = False) -> List[int]:
    """Ask for comma-separated 1-based indices and return zero-based unique indices."""
    while True:
        raw = _read(prompt).replace("，", ",").replace(" ", "")
        if raw == "":
            if allow_empty:
                return []
            print("输入错误：请至少选择一项。")
            continue
        parts = [p for p in raw.split(",") if p != ""]
        try:
            numbers = [int(p) for p in parts]
        except ValueError:
            print("输入错误：请输入以逗号分隔的编号。")
            continue
        if any(n < 1 or n > count for n in numbers):
            print(f"输入错误：编号必须在 1 到 {count} 之间。")
            continue
        unique = list(dict.fromkeys(n - 1 for n in numbers))
        if len(unique) < min_count:
            print(f"输入错误：至少需要选择 {min_count} 项。")
            continue
        if max_count is not None and len(unique) > max_count:
            print(f"输入错误：最多只能选择 {max_count} 项。")
            continue
        return unique
