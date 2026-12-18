"""Terminal color helpers."""

import os


class Color:
    """ANSI escape codes for terminal text colors."""

    RESET = "\033[0m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    BLUE = "\033[34m"


def colorize(text, color):
    """Wrap text with an ANSI color code. Returns text unchanged when color is None."""
    if not color:
        return text
    return f"{color}{text}{Color.RESET}"


def enable_ansi():
    """Enable ANSI escape processing on Windows consoles."""
    if os.name == "nt":
        os.system("")
