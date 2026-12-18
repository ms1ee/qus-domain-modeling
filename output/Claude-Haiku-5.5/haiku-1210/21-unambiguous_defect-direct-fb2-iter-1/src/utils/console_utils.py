"""Terminal color helpers based on ANSI escape codes."""

import os

RESET = "\033[0m"

COLOR_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
    "default": "",
}


def enable_ansi() -> None:
    """Enable ANSI escape processing on Windows terminals."""
    if os.name == "nt":
        os.system("")


def colorize(text: str, color: str) -> str:
    """Wrap text with the ANSI code for the given color name."""
    code = COLOR_CODES.get(color, "")
    if not code:
        return text
    return f"{code}{text}{RESET}"
