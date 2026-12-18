"""ASCII board rendering helpers shared by all board games."""

STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
ROW_LABEL_WIDTH = 2


def render_grid(cells, col_labels, row_labels, style="standard", extra_lines=None):
    """Render a grid of cell strings with column/row labels.

    extra_lines maps a row index to a text line printed right after that row.
    """
    separator = STYLE_SEPARATORS.get(style, " ")
    extra_lines = extra_lines or {}
    lines = ["   " + separator.join(col_labels)]
    for index, row in enumerate(cells):
        label = str(row_labels[index]).rjust(ROW_LABEL_WIDTH)
        lines.append(f"{label} " + separator.join(row))
        if index in extra_lines:
            lines.append(extra_lines[index])
    return "\n".join(lines)
