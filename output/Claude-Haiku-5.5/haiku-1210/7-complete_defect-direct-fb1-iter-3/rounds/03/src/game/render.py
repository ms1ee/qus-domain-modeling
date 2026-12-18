"""Shared ASCII rendering helpers for board games (compact / standard / expanded styles)."""

CELL_WIDTH = {"compact": 1, "standard": 3, "expanded": 5}


def render_grid(cells, col_labels, row_labels, style="standard", extra_after=None):
    """Render a 2-D list of cell strings.

    extra_after: optional {row_index: text} lines inserted after a row.
    """
    style = style if style in CELL_WIDTH else "standard"
    extra_after = extra_after or {}
    lines = []
    if style == "compact":
        for r, row in enumerate(cells):
            lines.append(" ".join(str(cell) for cell in row))
            if r in extra_after:
                lines.append(extra_after[r])
        return "\n".join(lines)

    width = CELL_WIDTH[style]
    label_width = max(len(str(label)) for label in row_labels) + 1
    lines.append(" " * label_width + "".join(str(c).center(width) for c in col_labels))
    for r, row in enumerate(cells):
        label = str(row_labels[r]).rjust(label_width)
        lines.append(label + "".join(str(cell).center(width) for cell in row))
        if style == "expanded" and r < len(cells) - 1:
            lines.append("")
        if r in extra_after:
            lines.append(" " * label_width + extra_after[r])
    return "\n".join(lines)
