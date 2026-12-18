"""Text formatting helpers for terminal tables and colors."""

import unicodedata

RESET_CODE = "\033[0m"


def display_width(text):
    """Return the terminal display width of text (wide CJK characters count as 2)."""
    width = 0
    for char in str(text):
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def pad(text, width):
    """Right-pad text with spaces so that its display width equals width."""
    text = str(text)
    return text + " " * max(0, width - display_width(text))


def format_table(headers, rows):
    """Format headers and rows as a plain-text aligned table."""
    headers = [str(h) for h in headers]
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in str_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], display_width(cell))

    def format_row(cells):
        return "  ".join(pad(cell, widths[i]) for i, cell in enumerate(cells)).rstrip()

    lines = [format_row(headers), "  ".join("-" * w for w in widths)]
    lines.extend(format_row(row) for row in str_rows)
    return "\n".join(lines)


def colorize(text, color_code, enabled=True):
    """Wrap text in an ANSI color code if coloring is enabled."""
    if not enabled or not color_code:
        return text
    return f"{color_code}{text}{RESET_CODE}"
