"""Console helpers: ANSI colors and validated user input."""

import os

ANSI_RESET = "\033[0m"
COLOR_CODES = {
    "red": "31",
    "blue": "34",
    "green": "32",
}


def enable_terminal_colors():
    """Enable ANSI escape handling on Windows consoles."""
    if os.name == "nt":
        os.system("")


def colorize(text, color=None):
    """Wrap text in ANSI color codes. None means default terminal color."""
    if not color:
        return text
    code = COLOR_CODES.get(color)
    if code is None:
        return text
    return f"\033[{code}m{text}{ANSI_RESET}"


def ask(prompt):
    return input(prompt).strip()


def ask_yes_no(prompt):
    while True:
        answer = ask(prompt).lower()
        if answer in ("y", "yes", "是"):
            return True
        if answer in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_positive_int(prompt):
    while True:
        text = ask(prompt)
        try:
            value = int(text)
        except ValueError:
            print("请输入正整数。")
            continue
        if value <= 0:
            print("请输入正整数。")
            continue
        return value
