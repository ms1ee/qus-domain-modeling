"""Terminal helpers: ANSI colors and safe user input."""

import os

RESET = "\033[0m"
_COLOR_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
}
# Colors are assigned by prize position: first, second, third prize.
_PRIZE_COLORS = ["red", "blue", "green"]


def enable_ansi():
    """Enable ANSI escape sequences on Windows terminals."""
    if os.name == "nt":
        os.system("")


def colorize(text, color=None):
    """Wrap text in an ANSI color code. Unknown colors return plain text."""
    code = _COLOR_CODES.get(color)
    if not code:
        return text
    return f"{code}{text}{RESET}"


def prize_color(position):
    """Return the color for a 0-based prize position (None means default color)."""
    if 0 <= position < len(_PRIZE_COLORS):
        return _PRIZE_COLORS[position]
    return None


def prompt(message):
    """Read a stripped line from the user. Exits cleanly when input is closed."""
    try:
        return input(message).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def confirm(message):
    """Ask a yes/no question and return True for yes."""
    while True:
        answer = prompt(f"{message} (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer y or n.")
