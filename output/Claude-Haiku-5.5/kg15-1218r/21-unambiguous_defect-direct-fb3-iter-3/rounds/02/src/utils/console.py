"""Console helpers: ANSI colors and safe user input."""

import os

RESET = "\033[0m"
ANSI_COLORS = {
    "red": "\033[91m",
    "blue": "\033[94m",
    "green": "\033[92m",
}


def colors_enabled():
    """Colors are disabled when the NO_COLOR environment variable is set."""
    return "NO_COLOR" not in os.environ


def colorize(text, color):
    """Wrap text with an ANSI color code if color is given and enabled."""
    if color is None or not colors_enabled():
        return text
    return f"{ANSI_COLORS[color]}{text}{RESET}"


def prize_color(position):
    """Return the color for a prize by its position (0-based) in the draw order.

    First prize -> red, second -> blue, third -> green, others -> default (None).
    """
    return {0: "red", 1: "blue", 2: "green"}.get(position)


def ask(prompt=""):
    """Read a stripped line from standard input."""
    return input(prompt).strip()


def ask_yes_no(prompt):
    """Return True only for an explicit yes answer (default is no)."""
    answer = ask(prompt).lower()
    return answer in ("y", "yes", "是")
