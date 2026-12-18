"""Console helpers: input prompts, ANSI colors and table formatting."""

import unicodedata


RESET = "\033[0m"
ANSI_COLORS = {
    "red": "\033[31m",
    "green": "\033[32m",
    "blue": "\033[34m",
}


def colorize(text, color=None):
    """Wrap text in an ANSI color code; unknown or None colors leave text unchanged."""
    if color not in ANSI_COLORS:
        return text
    return f"{ANSI_COLORS[color]}{text}{RESET}"


def ask(prompt):
    return input(prompt).strip()


def ask_int(prompt, min_value=None, max_value=None):
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Invalid input: please enter an integer.")
            continue
        if min_value is not None and value < min_value:
            print(f"Value must be at least {min_value}.")
            continue
        if max_value is not None and value > max_value:
            print(f"Value must be at most {max_value}.")
            continue
        return value


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def display_width(text):
    """Terminal display width; East Asian wide characters count as two columns."""
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def _pad(text, width):
    text = str(text)
    return text + " " * (width - display_width(text))


def format_table(headers, rows):
    """Return the lines of a plain-text aligned table."""
    headers = [str(h) for h in headers]
    rows = [[str(cell) for cell in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))

    def fmt(cells):
        return "  ".join(_pad(cell, width) for cell, width in zip(cells, widths)).rstrip()

    lines = [fmt(headers), "  ".join("-" * w for w in widths)]
    lines.extend(fmt(row) for row in rows)
    return lines


def print_table(headers, rows, color=None):
    for line in format_table(headers, rows):
        print(colorize(line, color))
