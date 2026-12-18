"""Text table formatting helpers."""

import unicodedata


def text_width(text):
    """Return the terminal display width of text (wide CJK chars count as 2)."""
    return sum(
        2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        for ch in str(text)
    )


def _pad(text, width):
    text = str(text)
    return text + " " * (width - text_width(text))


def format_table(headers, rows):
    """Format headers and rows into an aligned plain-text table."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [text_width(header) for header in headers]
    for row in str_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], text_width(cell))

    def render(cells):
        return "  ".join(_pad(cell, widths[i]) for i, cell in enumerate(cells)).rstrip()

    separator = "-" * (sum(widths) + 2 * (len(widths) - 1))
    lines = [render(headers), separator]
    lines.extend(render(row) for row in str_rows)
    return "\n".join(lines)
