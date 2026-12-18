"""Plain-text table formatting that accounts for East Asian wide characters."""

import unicodedata


def display_width(text):
    """Return the terminal display width of a string."""
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def _pad(text, width):
    text = str(text)
    return text + " " * max(0, width - display_width(text))


def format_table(headers, rows):
    """Format headers and rows as an aligned text table and return it as a string."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))

    lines = []
    lines.append("  ".join(_pad(h, widths[i]) for i, h in enumerate(headers)))
    lines.append("  ".join("-" * w for w in widths))
    for row in str_rows:
        lines.append("  ".join(_pad(cell, widths[i]) for i, cell in enumerate(row)))
    return "\n".join(lines)
