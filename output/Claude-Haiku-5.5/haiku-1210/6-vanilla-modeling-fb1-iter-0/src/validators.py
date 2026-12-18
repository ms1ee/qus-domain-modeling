"""Input validation helpers and navigation control. All prompts and messages are in Chinese."""
import math
import os
import re

from utils import is_numeric_column

RECOVERABLE_ERRORS = (ValueError, KeyError, TypeError, OSError, ImportError, IndexError, ZeroDivisionError)

MSG_EMPTY = "输入不能为空，请重新输入。"
MSG_INVALID_CHOICE = "输入无效：请从可选编号中选择。"
MSG_INVALID_INT = "输入无效：请输入整数。"
MSG_INVALID_FLOAT = "输入无效：请输入数字。"
MSG_YES_NO = "输入无效：请输入 y（是）或 n（否）。"

_COMMAND_RE = re.compile(r"g([1-6])")


class NavigationRequest(Exception):
    """Raised when the user asks to return to the main menu or switch functions."""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


class QuitRequest(Exception):
    """Raised when the user asks to quit the program."""


def read_input(prompt: str, strip: bool = True) -> str:
    """Read a line from the user. Handles global commands: m (main menu), gN (switch), q (quit)."""
    raw = input(prompt)
    token = raw.strip().lower()
    if token == "q":
        raise QuitRequest()
    if token == "m":
        raise NavigationRequest("main")
    matched = _COMMAND_RE.fullmatch(token)
    if matched:
        raise NavigationRequest(matched.group(1))
    return raw.strip() if strip else raw


def _range_text(min_value, max_value) -> str:
    if min_value is not None and max_value is not None:
        return f"{min_value} 到 {max_value} 之间"
    if min_value is not None:
        return f"不小于 {min_value}"
    return f"不大于 {max_value}"


def ask_nonempty(prompt: str) -> str:
    while True:
        text = read_input(prompt)
        if text:
            return text
        print(MSG_EMPTY)


def ask_text(prompt: str, default: str = "") -> str:
    """Ask for free text (keeps inner/outer spaces). Empty input returns default.
    The literal sequence \\t is converted to a Tab character."""
    raw = read_input(prompt, strip=False)
    if raw == "":
        return default
    if raw == "\\t":
        return "\t"
    return raw


def ask_int(prompt: str, default=None, min_value=None, max_value=None) -> int:
    while True:
        text = read_input(prompt)
        if text == "":
            if default is not None:
                return default
            print(MSG_EMPTY)
            continue
        try:
            value = int(text)
        except ValueError:
            print(MSG_INVALID_INT)
            continue
        if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
            print(f"输入超出范围：请输入{_range_text(min_value, max_value)}的整数。")
            continue
        return value


def ask_float(prompt: str, default=None, min_value=None, max_value=None) -> float:
    while True:
        text = read_input(prompt)
        if text == "":
            if default is not None:
                return default
            print(MSG_EMPTY)
            continue
        try:
            value = float(text)
        except ValueError:
            print(MSG_INVALID_FLOAT)
            continue
        if not math.isfinite(value):
            print(MSG_INVALID_FLOAT)
            continue
        if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
            print(f"输入超出范围：请输入{_range_text(min_value, max_value)}的数字。")
            continue
        return value


def ask_choice(prompt: str, options: dict) -> str:
    """Display options (key -> label) and return the selected key."""
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        text = read_input(prompt)
        if text in options:
            return text
        print(MSG_INVALID_CHOICE)


def ask_yes_no(prompt: str) -> bool:
    while True:
        text = read_input(prompt).lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print(MSG_YES_NO)


def ask_file_path(prompt: str, extensions=(".xlsx", ".xls")) -> str:
    while True:
        path = read_input(prompt).strip('"').strip("'")
        if not path:
            print(MSG_EMPTY)
            continue
        if not os.path.isfile(path):
            print(f"文件不存在：{path}，请重新输入。")
            continue
        if os.path.splitext(path)[1].lower() not in extensions:
            print(f"文件格式不支持，仅支持以下格式：{', '.join(extensions)}")
            continue
        return path


def _resolve_column(token: str, columns: list):
    if token in columns:
        return token
    if token.isdigit():
        index = int(token)
        if 1 <= index <= len(columns):
            return columns[index - 1]
    return None


def ask_column_list(prompt: str, df, numeric_only: bool = False, allow_empty: bool = False, multiple: bool = True) -> list:
    """Ask for one or more field names (or 1-based indices). Validates existence and type."""
    columns = [str(c) for c in df.columns]
    while True:
        text = read_input(prompt)
        if not text:
            if allow_empty:
                return []
            print(MSG_EMPTY)
            continue
        tokens = [t.strip() for t in re.split(r"[,，]", text) if t.strip()]
        if not tokens:
            print(MSG_EMPTY)
            continue
        if not multiple and len(tokens) != 1:
            print("只能选择一个字段，请重新输入。")
            continue
        selected = []
        error = None
        for token in tokens:
            name = _resolve_column(token, columns)
            if name is None:
                error = f"字段不存在：{token}，请重新输入。"
                break
            if numeric_only and not is_numeric_column(df[name]):
                error = f"字段 {name} 不是数值型，请重新选择。"
                break
            if name not in selected:
                selected.append(name)
        if error:
            print(error)
            continue
        if selected:
            return selected


def ask_column(prompt: str, df, numeric_only: bool = False) -> str:
    return ask_column_list(prompt, df, numeric_only=numeric_only, allow_empty=False, multiple=False)[0]
