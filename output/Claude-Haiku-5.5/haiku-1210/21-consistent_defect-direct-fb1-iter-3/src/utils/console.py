"""Terminal color helpers using ANSI escape codes."""

import os
import sys

RESET = "\033[0m"
RED = "\033[31m"
BLUE = "\033[34m"
GREEN = "\033[32m"


def enable_ansi() -> None:
    """Enable ANSI escape processing on Windows terminals."""
    if os.name == "nt":
        os.system("")


def colorize(text: str, color) -> str:
    """Wrap text in an ANSI color when writing to an interactive terminal."""
    if color is None or not sys.stdout.isatty():
        return text
    return f"{color}{text}{RESET}"
