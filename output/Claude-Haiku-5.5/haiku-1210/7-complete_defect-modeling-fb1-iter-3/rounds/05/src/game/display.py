"""ASCII board rendering helpers shared by all games."""

DISPLAY_STYLES = ("compact", "standard", "expanded")
_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


def normalize_style(style):
    return style if style in _SEPARATORS else "standard"


def render_grid(cells, row_labels, col_labels, style="standard", after_row=None):
    """Render a grid of single-cell strings with row/column labels.

    compact:  cells touch each other
    standard: one space between cells
    expanded: two spaces between cells and a blank line between rows
    after_row: optional {row_index: text} lines inserted after a row
    """
    style = normalize_style(style)
    separator = _SEPARATORS[style]
    after_row = after_row or {}
    label_width = max(len(label) for label in row_labels) if row_labels else 1
    lines = [" " * (label_width + 1) + separator.join(col_labels)]
    last = len(cells) - 1
    for r, row in enumerate(cells):
        lines.append(f"{row_labels[r]:>{label_width}} " + separator.join(row))
        if r in after_row:
            lines.append(after_row[r])
        if style == "expanded" and r < last:
            lines.append("")
    return "\n".join(lines)
