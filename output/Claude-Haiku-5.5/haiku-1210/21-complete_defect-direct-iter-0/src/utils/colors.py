import os

ANSI_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
    "reset": "\033[0m",
}


def enable_ansi():
    """Enable ANSI escape sequence processing on Windows terminals."""
    if os.name == "nt":
        os.system("")


def colorize(text, color):
    if color is None or color not in ANSI_CODES:
        return text
    return f"{ANSI_CODES[color]}{text}{ANSI_CODES['reset']}"
