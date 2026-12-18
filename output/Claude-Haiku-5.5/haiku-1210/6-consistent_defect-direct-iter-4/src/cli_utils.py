"""Input validation helpers and navigation for the interactive command-line interface."""

import math
import re

MAX_SECTION = 6
_JUMP_PATTERN = re.compile(r"^/(\d+)$")


class JumpRequest(BaseException):
    """Raised when the user types /<n> to switch directly to another module.

    Derives from BaseException so that generic ``except Exception`` handlers
    do not swallow navigation requests.
    """

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def read_input(prompt):
    """Read one line of user input.

    A line of the form /<n> (0 <= n <= 6) raises JumpRequest so the caller can
    switch module directly. Any other line is returned stripped.
    """
    raw = input(prompt).strip()
    match = _JUMP_PATTERN.match(raw)
    if match:
        target = int(match.group(1))
        if target <= MAX_SECTION:
            raise JumpRequest(target)
    return raw


def ask_int(prompt, minimum=None, maximum=None, default=None):
    """Ask for an integer within an optional range."""
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = read_input(f"{prompt}{hint}：")
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
            print(f"输入超出范围，允许的取值为 {minimum} 至 {maximum}。")
            continue
        return value


def ask_float(prompt, minimum=None, default=None):
    """Ask for a finite floating point number not smaller than minimum."""
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = read_input(f"{prompt}{hint}：")
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入无效，请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入无效，数值必须为有限数字。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入不能小于 {minimum}。")
            continue
        return value


def ask_text(prompt, allow_empty=False, default=None):
    """Ask for a non-empty text unless allow_empty is True."""
    hint = f"（默认 {default}）" if default is not None else ""
    while True:
        raw = read_input(f"{prompt}{hint}：")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_yes_no(prompt, default=False):
    """Ask a yes/no question. Accepts y/n, 是/否, 1/0."""
    default_text = "是" if default else "否"
    while True:
        raw = read_input(f"{prompt}（y/n，默认{default_text}）：").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是", "1"):
            return True
        if raw in ("n", "no", "否", "0"):
            return False
        print("输入无效，请输入 y（是）或 n（否）。")


def ask_index(prompt, count):
    """Ask for a menu index between 0 and count (0 means back/exit)."""
    return ask_int(prompt, 0, count)


def ask_choice(prompt, options, default=1):
    """Show numbered options [(value, label), ...] and return the chosen value."""
    for number, (_, label) in enumerate(options, 1):
        print(f"  {number}. {label}")
    index = ask_int(prompt, 1, len(options), default=default)
    return options[index - 1][0]


def _column_lookup(columns):
    return {str(column): column for column in columns}


def _print_columns(columns):
    for number, column in enumerate(columns, 1):
        print(f"  {number}. {column}")


def ask_column(prompt, columns):
    """Ask for one field by number or by name."""
    if not columns:
        raise ValueError("当前数据没有可选字段。")
    _print_columns(columns)
    lookup = _column_lookup(columns)
    while True:
        raw = read_input(f"{prompt}（输入编号或字段名）：")
        if raw in lookup:
            return lookup[raw]
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        print("字段不存在或编号超出范围，请重新输入。")


def ask_columns(prompt, columns):
    """Ask for one or more fields separated by commas (numbers or names)."""
    if not columns:
        raise ValueError("当前数据没有可选字段。")
    _print_columns(columns)
    lookup = _column_lookup(columns)
    while True:
        raw = read_input(f"{prompt}（多个字段用逗号分隔）：")
        tokens = [token.strip() for token in re.split(r"[,，]", raw) if token.strip()]
        if not tokens:
            print("请至少选择一个字段。")
            continue
        selected = []
        invalid = None
        for token in tokens:
            if token in lookup:
                resolved = lookup[token]
            elif token.isdigit() and 1 <= int(token) <= len(columns):
                resolved = columns[int(token) - 1]
            else:
                invalid = token
                break
            if resolved not in selected:
                selected.append(resolved)
        if invalid is not None:
            print(f"字段不存在：{invalid}，请重新输入。")
            continue
        return selected
