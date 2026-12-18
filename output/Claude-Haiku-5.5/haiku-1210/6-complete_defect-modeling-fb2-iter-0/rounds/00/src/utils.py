"""Input validation and console helper functions (Chinese prompts)."""
import re


class InputCancelled(Exception):
    """Raised when standard input is closed or interrupted."""


class NavigationRequest(Exception):
    """Raised when the user types a navigation command such as ::3 or ::m."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


_NAV_ALIASES = {"m": "main", "main": "main", "q": "0", "quit": "0", "exit": "0"}


def read_line(prompt=""):
    """Read one line. Lines starting with '::' are navigation commands."""
    try:
        raw = input(prompt)
    except (EOFError, KeyboardInterrupt):
        raise InputCancelled()
    raw = raw.strip()
    if raw.startswith("::"):
        target = raw[2:].strip().lower()
        raise NavigationRequest(_NAV_ALIASES.get(target, target))
    return raw


def prompt_int(prompt, min_value=None, max_value=None, default=None):
    """Prompt until the user enters an integer within the given range."""
    while True:
        raw = read_line(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入一个整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：请输入不大于 {max_value} 的整数。")
            continue
        return value


def prompt_choice(prompt, valid_keys):
    """Prompt until the user enters one of the valid keys."""
    while True:
        raw = read_line(prompt)
        if raw in valid_keys:
            return raw
        print(f"输入错误：请输入有效编号（可选：{'、'.join(valid_keys)}）。")


def prompt_yes_no(prompt, default=False):
    """Prompt for a yes/no answer."""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_line(f"{prompt} {hint}：").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y（是）或 n（否）。")


def prompt_nonempty(prompt):
    """Prompt until a non-empty string is entered."""
    while True:
        raw = read_line(prompt)
        if raw:
            return raw
        print("输入错误：内容不能为空，请重新输入。")


def prompt_optional(prompt, default=""):
    """Prompt for an optional string; blank input returns the default."""
    raw = read_line(prompt)
    return raw if raw else default


def print_title(text):
    print(f"\n{'=' * 8} {text} {'=' * 8}")


def parse_index_list(raw, upper):
    """Parse comma-separated 1-based indexes, e.g. '1,3'. Raises ValueError (Chinese)."""
    tokens = [token for token in re.split(r"[,，\s]+", raw.strip()) if token]
    if not tokens:
        raise ValueError("请至少输入一个编号。")
    result = []
    for token in tokens:
        if not token.isdigit():
            raise ValueError(f"'{token}' 不是有效的编号。")
        number = int(token)
        if not 1 <= number <= upper:
            raise ValueError(f"编号 {number} 超出范围（1-{upper}）。")
        if number not in result:
            result.append(number)
    return result
