"""Terminal color helpers."""

import os
import sys


class Color:
    RESET = "\033[0m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    BLUE = "\033[34m"


def enable_ansi():
    """Enable ANSI escape handling on Windows terminals."""
    if os.name == "nt":
        os.system("")


def colorize(text, color):
    """Wrap text with an ANSI color when writing to an interactive terminal."""
    if not color or not sys.stdout.isatty():
        return text
    return f"{color}{text}{Color.RESET}"
