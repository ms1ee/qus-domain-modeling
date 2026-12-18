import os
import unicodedata


def display_width(text):
    """Approximate terminal display width (East Asian wide characters count as 2)."""
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def format_table(headers, rows):
    """Return a plain-text table string with aligned columns."""
    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))

    def fmt(cells):
        parts = [cell + " " * (widths[i] - display_width(cell)) for i, cell in enumerate(cells)]
        return "  ".join(parts).rstrip()

    lines = [fmt(headers), "  ".join("-" * w for w in widths)]
    lines.extend(fmt(row) for row in str_rows)
    return "\n".join(lines)


def enable_ansi_colors():
    """Enable ANSI escape sequence processing on Windows consoles."""
    if os.name == "nt":
        os.system("")
