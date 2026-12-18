"""Interactive input helpers with validation and Chinese error prompts."""
import math
import os

MENU_KEYS = ["import", "format", "clean", "stats", "export", "history"]


class MenuSwitch(Exception):
    """Raised when the user asks to jump to another menu directly (@n) or to the main menu (m)."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class CancelAction(Exception):
    """Raised when the user chooses '0' to go back / cancel the current action."""


def read_input(message):
    """Read one line. Handles global shortcuts: 'm' returns to main menu, '@n' jumps to menu n."""
    while True:
        raw = input(message).strip()
        if raw.lower() == "m":
            raise MenuSwitch("main")
        if raw.startswith("@"):
            number = raw[1:]
            if number.isdigit() and 1 <= int(number) <= len(MENU_KEYS):
                raise MenuSwitch(MENU_KEYS[int(number) - 1])
            print(f"输入无效：菜单编号应为 @1 至 @{len(MENU_KEYS)}。")
            continue
        return raw


def ask_option(title, options, allow_back=True):
    """Show a numbered option list and return the zero-based index of the selection."""
    print(f"\n{title}")
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    if allow_back:
        print("  0. 返回")
    while True:
        raw = read_input("请输入选项编号：")
        if allow_back and raw == "0":
            raise CancelAction()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        hint = "或 0 返回" if allow_back else ""
        print(f"输入无效：请输入 1 到 {len(options)} 之间的编号{hint}。")


def ask_int(message, default=None, min_value=None, max_value=None):
    while True:
        raw = read_input(message)
        if raw == "" and default is not None:
            return int(default)
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：请输入不小于 {min_value} 的整数。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：请输入不大于 {max_value} 的整数。")
            continue
        return value


def ask_float(message, default=None, min_value=None):
    while True:
        raw = read_input(message)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：数字必须为有限值。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：请输入不小于 {min_value} 的数字。")
            continue
        return value


def ask_text(message, default=None, allow_empty=False):
    while True:
        raw = read_input(message)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入不能为空，请重新输入。")
            continue
        return raw


def ask_yes_no(message, default=False):
    suffix = " (y/n，默认 {})：".format("y" if default else "n")
    while True:
        raw = read_input(message + suffix).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_path(message):
    while True:
        raw = read_input(message).strip().strip('"').strip("'")
        if raw and os.path.isfile(raw):
            return raw
        print("输入无效：文件不存在，请重新输入。")
