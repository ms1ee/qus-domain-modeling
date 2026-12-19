"""Text formatting helpers: display width aware padding, timestamps and tables."""

import datetime
import unicodedata


def display_width(text):
    """Return the terminal display width of a string (CJK characters count as 2)."""
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def pad(text, width, align="left"):
    text = str(text)
    fill = max(0, width - display_width(text))
    if align == "right":
        return " " * fill + text
    return text + " " * fill


def format_timestamp(timestamp):
    if timestamp is None:
        return "-"
    return datetime.datetime.fromtimestamp(int(timestamp)).strftime("%Y-%m-%d %H:%M:%S")


def print_table(headers, rows):
    """Print a simple aligned table."""
    table = [[str(h) for h in headers]]
    for row in rows:
        table.append(["" if cell is None else str(cell) for cell in row])
    widths = [max(display_width(line[i]) for line in table) for i in range(len(headers))]
    for index, line in enumerate(table):
        print("  ".join(pad(cell, widths[i]) for i, cell in enumerate(line)).rstrip())
        if index == 0:
            print("  ".join("-" * w for w in widths))
