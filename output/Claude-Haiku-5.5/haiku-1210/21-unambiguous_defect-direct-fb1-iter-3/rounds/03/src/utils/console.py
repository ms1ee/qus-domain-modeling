"""Console helpers: ANSI colors, table formatting and prompts."""

import os
import sys
import unicodedata


class Color:
    RED = "\033[91m"
    BLUE = "\033[94m"
    GREEN = "\033[92m"
    RESET = "\033[0m"


def enable_ansi():
    """Enable ANSI escape processing on Windows consoles."""
    if os.name == "nt":
        os.system("")


def colorize(text, color):
    if not color or not sys.stdout.isatty():
        return text
    return f"{color}{text}{Color.RESET}"


def display_width(text):
    """Terminal width of text, counting East Asian wide characters as 2 columns."""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def _pad(text, width):
    return str(text) + " " * (width - display_width(text))


def format_table(headers, rows):
    """Format rows as a plain-text table."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))

    def render(cells):
        return " | ".join(_pad(cell, width) for cell, width in zip(cells, widths))

    separator = "-+-".join("-" * w for w in widths)
    return "\n".join([render(headers), separator] + [render(r) for r in str_rows])


def ask_yes_no(prompt):
    answer = input(f"{prompt} [y/N]: ").strip().lower()
    return answer in ("y", "yes")
