"""Terminal helpers: ANSI colors and simple prompts."""

import os

RESET = "\033[0m"
RED = "\033[31m"
BLUE = "\033[34m"
GREEN = "\033[32m"


def enable_ansi_colors():
    """Enable ANSI escape sequences on Windows terminals."""
    if os.name == "nt":
        os.system("")


def colorize(text, color=None):
    """Wrap text with an ANSI color code if a color is given."""
    if not color:
        return text
    return f"{color}{text}{RESET}"


def ask_yes_no(message, input_func=input):
    """Ask a yes/no question repeatedly until a valid answer is given."""
    while True:
        answer = input_func(message).strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer 'y' or 'n'.")
