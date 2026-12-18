"""Board rendering and formatting helpers.

Rendering supports three display styles: compact, standard and expanded.
Wide (CJK) characters are measured as two terminal columns so that the
Chinese piece names of Xiangqi stay aligned.
"""
import time
import unicodedata

VALID_STYLES = ("compact", "standard", "expanded")
_GAPS = {"compact": 1, "standard": 2, "expanded": 3}


def display_width(text):
    """Return the number of terminal columns used by text."""
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def pad(text, width):
    """Pad text on the right so that it occupies the given terminal width."""
    return str(text) + " " * max(0, width - display_width(text))


def render_board(cells, row_labels, col_labels, style="standard",
                 cell_width=1, river=False):
    """Render a grid of cell strings as a multi-line ASCII board.

    cells: list of rows, each row a list of strings.
    river: when True, a "楚河 汉界" line is drawn after row index 4.
    """
    if style not in _GAPS:
        style = "standard"
    gap = " " * _GAPS[style]
    label_width = max(display_width(str(label)) for label in row_labels)
    lines = []
    header = " " * (label_width + 1)
    header += "".join(pad(label, cell_width) + gap for label in col_labels)
    lines.append(header.rstrip())
    columns = len(col_labels)
    row_width = label_width + 1 + columns * (cell_width + len(gap)) - len(gap)
    for index, row in enumerate(cells):
        label = str(row_labels[index]).rjust(label_width)
        line = label + " " + "".join(pad(cell, cell_width) + gap for cell in row)
        lines.append(line.rstrip())
        if style == "expanded" and index != len(cells) - 1:
            lines.append("")
        if river and index == 4:
            inner = max(2, row_width - (label_width + 1) - 10)
            lines.append(" " * (label_width + 1) + "楚 河" + " " * inner + "汉 界")
            if style == "expanded":
                lines.append("")
    return "\n".join(lines)


def format_timestamp(timestamp):
    """Format a Unix timestamp for display."""
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(timestamp)))
