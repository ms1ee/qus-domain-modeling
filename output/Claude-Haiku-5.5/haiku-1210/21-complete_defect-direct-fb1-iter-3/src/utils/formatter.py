"""Plain-text table formatting that accounts for East Asian wide characters."""

import unicodedata


def display_width(text) -> int:
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def _pad(text, width: int) -> str:
    text = str(text)
    return text + " " * (width - display_width(text))


def format_table(headers, rows) -> str:
    """Return an ASCII table string for the given headers and rows."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))
    separator = "+" + "+".join("-" * (w + 2) for w in widths) + "+"

    def render(cells):
        return "|" + "|".join(" " + _pad(c, w) + " " for c, w in zip(cells, widths)) + "|"

    lines = [separator, render(headers), separator]
    for row in str_rows:
        lines.append(render(row))
    lines.append(separator)
    return "\n".join(lines)
