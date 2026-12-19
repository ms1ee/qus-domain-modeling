import sys
import unicodedata

ANSI_RESET = "\033[0m"
ANSI_COLORS = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
}
RANK_COLORS = ["red", "blue", "green"]


def colorize(text, color):
    """Wrap text with ANSI color codes; returns text unchanged when color is None."""
    if not color or color not in ANSI_COLORS:
        return text
    return f"{ANSI_COLORS[color]}{text}{ANSI_RESET}"


def rank_color(rank_index):
    """0 -> red (first), 1 -> blue (second), 2 -> green (third), others -> default."""
    if 0 <= rank_index < len(RANK_COLORS):
        return RANK_COLORS[rank_index]
    return None


def display_width(text):
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def _pad(text, width):
    return str(text) + " " * (width - display_width(text))


def format_table(headers, rows):
    headers = [str(h) for h in headers]
    rows = [[str(c) for c in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))

    def fmt(cells):
        return "  ".join(_pad(c, widths[i]) for i, c in enumerate(cells)).rstrip()

    separator = "  ".join("-" * w for w in widths)
    return [fmt(headers), separator] + [fmt(r) for r in rows]


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)


def ask_yes_no(prompt):
    while True:
        answer = ask(prompt).lower()
        if answer in ("y", "yes", "是"):
            return True
        if answer in ("n", "no", "否"):
            return False
        print("Please answer y or n.")
